run_omop_conversion <- function(
    connection_factory, vocabulary_dir, vocabulary_manifest,
    convert = FALSE, synonym_width_only = FALSE, parser_only = FALSE,
    cdm_schema = "cdm", source_schema = "native",
    output = "/lakehouse/default/Files/r-compat/omop.json") {
  stopifnot(grepl("^[a-z][a-z0-9_]*$", cdm_schema),
            grepl("^[a-z][a-z0-9_]*$", source_schema))
  result <- list(status = "RUNNING", stage = "input_verification",
                 cdm_version = "5.4", synthea_version = "3.3.0",
                 timings_seconds = list(), memory = list(), vocabulary = list())
  conn <- NULL
  instrumentation_active <- FALSE
  save_result <- function() {
    jsonlite::write_json(result, output, auto_unbox = TRUE, pretty = TRUE)
  }
  memory_snapshot <- function() {
    status <- readLines("/proc/self/status", warn = FALSE)
    kb <- function(field) {
      value <- grep(paste0("^", field, ":"), status, value = TRUE)
      stopifnot(length(value) == 1L)
      as.numeric(gsub("[^0-9]", "", value)) / 1024
    }
    runtime <- rJava::.jcall("java/lang/Runtime", "Ljava/lang/Runtime;", "getRuntime")
    list(r_gc_peak_mb = sum(gc()[, 6]),
         r_jvm_process_rss_mb = kb("VmRSS"),
         r_jvm_process_peak_rss_mb = kb("VmHWM"),
         jvm_max_heap_mb = as.double(rJava::.jcall(runtime, "J", "maxMemory")) / 1024^2,
         jvm_committed_heap_mb = as.double(rJava::.jcall(runtime, "J", "totalMemory")) / 1024^2,
         excludes_separate_spark_processes = TRUE)
  }
  stage <- function(name, work) {
    result$stage <<- name
    result$memory[[paste0(name, "_before")]] <<- memory_snapshot()
    save_result()
    started <- proc.time()[["elapsed"]]
    value <- force(work)
    result$timings_seconds[[name]] <<- unname(proc.time()[["elapsed"]] - started)
    result$memory[[paste0(name, "_after")]] <<- memory_snapshot()
    save_result()
    invisible(value)
  }
  scalar <- function(sql) {
    as.double(DatabaseConnector::querySql(conn, sql)[[1]][1])
  }
  save_result()
  on.exit({
    if (instrumentation_active) rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
    if (!is.null(conn)) {
      tryCatch(DatabaseConnector::disconnect(conn), error = function(error) {
        result$disconnect_failed <<- TRUE
        save_result()
        warning("OMOP connection cleanup failed; inspect the recorded build stage.", call. = FALSE)
      })
    }
  }, add = TRUE)
  tryCatch({
    expected <- jsonlite::fromJSON(vocabulary_manifest, simplifyVector = FALSE)
    required <- c("concept", "vocabulary", "concept_ancestor", "concept_relationship",
                  "relationship", "concept_synonym", "domain", "concept_class", "drug_strength")
    stopifnot(setequal(names(expected), required))
    create_schema <- function() {
      details <- connection_factory(TRUE)
      conn <<- DatabaseConnector::connect(details)
      DatabaseConnector::executeSql(conn, paste0(
        "IF SCHEMA_ID('", cdm_schema, "') IS NOT NULL ",
        "THROW 50001, 'OMOP build requires a fresh CDM schema.', 1; ",
        "EXEC('CREATE SCHEMA ", cdm_schema, "');"
      ))
      ETLSyntheaBuilder::CreateCDMTables(
        connectionDetails = details, cdmSchema = cdm_schema, cdmVersion = "5.4"
      )
      DatabaseConnector::disconnect(conn)
      conn <<- NULL
    }
    read_vocabulary <- function(name, boundary_only = FALSE) {
      path <- file.path(vocabulary_dir, paste0(toupper(name), ".csv"))
      if (identical(expected[[name]]$reader, "readr")) {
        table <- readr::read_tsv(
          path, col_types = readr::cols(.default = readr::col_character()),
          na = character(), trim_ws = FALSE, name_repair = "minimal",
          show_col_types = FALSE, progress = FALSE, lazy = FALSE
        )
        stopifnot(nrow(readr::problems(table)) == 0L)
        for (column in names(table)) table[[column]][is.na(table[[column]])] <- ""
        canonical <- tempfile(fileext = ".tsv")
        on.exit(unlink(canonical), add = TRUE)
        data.table::fwrite(table, canonical, sep = "\t", quote = TRUE,
                          na = "", qmethod = "double", eol = "\n", bom = FALSE)
        checksum <- digest::digest(file = canonical, algo = "sha256")
        result$csv_parsers[[name]] <<- list(
          rows = nrow(table), canonical_sha256 = checksum,
          canonical_match = identical(checksum, expected[[name]]$canonical_sha256)
        )
        save_result()
        stopifnot(nrow(table) == expected[[name]]$rows,
                  isTRUE(result$csv_parsers[[name]]$canonical_match))
      } else {
        stopifnot(identical(expected[[name]]$reader, "fread"), !boundary_only)
        table <- data.table::fread(path, stringsAsFactors = FALSE, header = TRUE,
                                  sep = "\t", na.strings = "")
        stopifnot(nrow(table) == expected[[name]]$rows)
      }
      raw <- table
      # Preserve the pinned upstream date, type and drug-strength NULL handling.
      if (name %in% c("concept", "concept_relationship", "drug_strength")) {
        for (column in c("valid_start_date", "valid_end_date")) {
          original <- table[[column]]
          converted <- as.Date(as.character(original), "%Y%m%d")
          stopifnot(!any(!is.na(original) & nzchar(as.character(original)) & is.na(converted)))
          table[[column]] <- converted
        }
      }
      table <- dplyr::tibble(readr::type_convert(
        table, col_types = readr::cols(), na = "", trim_ws = FALSE
      ))
      stopifnot(nrow(readr::problems(table)) == 0L)
      if (identical(expected[[name]]$reader, "readr")) {
        character_columns <- names(table)[vapply(table, is.character, logical(1))]
        preserved <- all(vapply(character_columns, function(column) {
          original <- raw[[column]]
          original[original == ""] <- NA_character_
          identical(enc2utf8(original), enc2utf8(table[[column]]))
        }, logical(1)))
        result$csv_parsers[[name]]$text_values_preserved <<- preserved
        save_result()
        stopifnot(preserved)
      }
      if (name == "drug_strength") {
        for (column in c("amount_value", "amount_unit_concept_id", "numerator_value",
                         "numerator_unit_concept_id", "denominator_value",
                         "denominator_unit_concept_id", "box_size")) {
          table[[column]][is.na(table[[column]])] <- 0
        }
      }
      if (boundary_only) {
        table <- table[unlist(expected[[name]]$boundary_indices), , drop = FALSE]
      }
      table
    }
    if (parser_only) {
      selected <- required[vapply(expected[required], function(x) {
        identical(x$reader, "readr")
      }, logical(1))]
      stopifnot(length(selected) > 0L)
      for (name in selected) {
        path <- file.path(vocabulary_dir, paste0(toupper(name), ".csv"))
        stopifnot(file.info(path)$size == expected[[name]]$bytes,
                  digest::digest(file = path, algo = "sha256") == expected[[name]]$sha256)
      }
      stage("parser_boundary_schema", create_schema())
      for (name in selected) {
        stage(paste0("parser_boundary_", name), {
          table <- read_vocabulary(name, boundary_only = TRUE)
          conn <- DatabaseConnector::connect(connection_factory(TRUE))
          rJava::.jcall("HdaaBulkCopyEvidence", "V", "begin")
          instrumentation_active <- TRUE
          DatabaseConnector::insertTable(
            conn, tableName = paste0(cdm_schema, ".", name), data = table,
            dropTableIfExists = FALSE, createTable = FALSE, bulkLoad = FALSE, progressBar = FALSE
          )
          counters <- rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
          instrumentation_active <- FALSE
          columns <- vapply(names(table), function(column) {
            stopifnot(grepl("^[a-z][a-z0-9_]*$", column))
            if (inherits(table[[column]], "Date")) {
              paste0("CONVERT(varchar(10), [", column, "], 23) AS [", column, "]")
            } else paste0("[", column, "]")
          }, character(1))
          returned <- DatabaseConnector::querySql(conn, paste0(
            "SELECT ", paste(columns, collapse = ", "), " FROM ", cdm_schema, ".", name
          ))
          names(returned) <- tolower(names(returned))
          preserved <- nrow(returned) == nrow(table) && setequal(names(returned), names(table))
          if (preserved) {
            normalized <- function(data) {
              setNames(lapply(names(table), function(column) {
                value <- data[[column]]
                if (is.numeric(table[[column]]) && !inherits(table[[column]], "Date")) {
                  format(as.numeric(value), scientific = FALSE, trim = TRUE,
                         digits = 17, na.encode = FALSE)
                } else enc2utf8(as.character(value))
              }), names(table))
            }
            left <- normalized(table)
            right <- normalized(returned)
            left_order <- do.call(order, left)
            right_order <- do.call(order, right)
            preserved <- all(vapply(names(table), function(column) {
              identical(left[[column]][left_order], right[[column]][right_order])
            }, logical(1)))
          }
          result$parser_boundaries[[name]] <- list(
            rows = nrow(returned), all_values_preserved = preserved,
            bulk_entries = counters[1], bulk_completions = counters[2], fallbacks = counters[3]
          )
          save_result()
          stopifnot(preserved, counters[1] > 0L, counters[1] == counters[2], counters[3] == 0L)
          DatabaseConnector::disconnect(conn)
          conn <- NULL
          rm(table, returned)
          gc()
        })
      }
      result$status <- "PASS"
      result$stage <- "complete"
      result$scope <- "Complete CSV-reader value checks and typed SQL boundary rows only; not a full vocabulary load."
      save_result()
      return(invisible(result))
    }
    boundary_rows <- NULL
    profile_synonyms <- function() {
      path <- file.path(vocabulary_dir, "CONCEPT_SYNONYM.csv")
      examples <- list(
        doubled_quote = 'id\tname\n1\t"x""y"\n',
        backslash_quote = 'id\tname\n1\t"x\\"y"\n',
        unquoted = 'id\tname\n1\tx"y\n'
      )
      result$parser_escape_cases <<- lapply(examples, function(text) {
        parsed <- data.table::fread(text = text, sep = "\t", stringsAsFactors = FALSE)$name
        list(characters = nchar(parsed), preserves_expected_value = identical(parsed, 'x"y'))
      })
      table <- data.table::fread(path, stringsAsFactors = FALSE, header = TRUE,
                                sep = "\t", na.strings = "")
      widths <- function(values) {
        characters <- nchar(values, type = "chars", keepNA = TRUE)
        bytes <- nchar(enc2utf8(values), type = "bytes", keepNA = TRUE)
        list(rows = length(values), max_characters = max(characters, na.rm = TRUE),
             max_utf8_bytes = max(bytes, na.rm = TRUE),
             over_1000_characters = sum(characters > 1000L, na.rm = TRUE),
             over_1000_utf8_bytes = sum(bytes > 1000L, na.rm = TRUE))
      }
      stopifnot(nrow(table) == expected$concept_synonym$rows)
      profile <- list(fread = widths(table$concept_synonym_name))
      table <- dplyr::tibble(readr::type_convert(
        df = table, col_types = readr::cols(), na = c("")
      ))
      profile$after_type_convert <- widths(table$concept_synonym_name)
      if (!is.null(expected$concept_synonym$r_parser_canonical_sha256)) {
        canonical <- tempfile(fileext = ".tsv")
        on.exit(unlink(canonical), add = TRUE)
        data.table::fwrite(table, canonical, sep = "\t", quote = TRUE,
                          na = "", qmethod = "double", eol = "\n", bom = FALSE)
        profile$canonical_sha256 <- digest::digest(file = canonical, algo = "sha256")
        profile$canonical_match <- identical(
          profile$canonical_sha256, expected$concept_synonym$r_parser_canonical_sha256
        )
        if (synonym_width_only && isTRUE(profile$canonical_match)) {
          indices <- head(order(nchar(table$concept_synonym_name), decreasing = TRUE), 10L)
          boundary_rows <<- data.frame(
            id = seq_along(indices), concept_synonym_name = table$concept_synonym_name[indices]
          )
        }
      }
      profile
    }
    validate_synonym_profile <- function() {
      if (!is.null(expected$concept_synonym$r_parser_canonical_sha256)) {
        stopifnot(isTRUE(result$synonym_parser$canonical_match),
                  result$synonym_parser$fread$over_1000_characters == 0L,
                  result$synonym_parser$after_type_convert$over_1000_utf8_bytes == 0L)
      }
    }
    if (synonym_width_only) {
      path <- file.path(vocabulary_dir, "CONCEPT_SYNONYM.csv")
      stopifnot(file.info(path)$size == expected$concept_synonym$bytes,
                digest::digest(file = path, algo = "sha256") == expected$concept_synonym$sha256)
      stage("synonym_width_diagnostic", {
        result$synonym_parser <- profile_synonyms()
        validate_synonym_profile()
      })
      if (!is.null(boundary_rows)) {
        stage("synonym_boundary_insert", {
          conn <- DatabaseConnector::connect(connection_factory(TRUE))
          DatabaseConnector::executeSql(conn, paste(
            "CREATE TABLE dbo.hdaa_synonym_boundary (id int NOT NULL,",
            "concept_synonym_name varchar(1000) NOT NULL);"
          ))
          rJava::.jcall("HdaaBulkCopyEvidence", "V", "begin")
          instrumentation_active <- TRUE
          DatabaseConnector::insertTable(
            connection = conn, tableName = "dbo.hdaa_synonym_boundary", data = boundary_rows,
            dropTableIfExists = FALSE, createTable = FALSE, bulkLoad = FALSE, progressBar = FALSE
          )
          counters <- rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
          instrumentation_active <- FALSE
          returned <- DatabaseConnector::querySql(conn, paste(
            "SELECT id, concept_synonym_name FROM dbo.hdaa_synonym_boundary ORDER BY id"
          ))
          names(returned) <- tolower(names(returned))
          result$synonym_boundary <- list(
            rows = nrow(returned), max_characters = max(nchar(returned$concept_synonym_name)),
            values_preserved = identical(returned$concept_synonym_name, boundary_rows$concept_synonym_name),
            bulk_entries = counters[1], bulk_completions = counters[2], fallbacks = counters[3]
          )
          stopifnot(nrow(returned) == nrow(boundary_rows),
                    isTRUE(result$synonym_boundary$values_preserved),
                    counters[1] > 0L, counters[1] == counters[2], counters[3] == 0L)
          DatabaseConnector::executeSql(conn, "DROP TABLE dbo.hdaa_synonym_boundary;")
          DatabaseConnector::disconnect(conn)
          conn <- NULL
        })
      }
      result$status <- "PASS"
      result$stage <- "complete"
      result$scope <- paste(
        "Synonym parser and optional varchar(1000) boundary diagnostic only;",
        "no full vocabulary loading or clinical conversion."
      )
      save_result()
      return(invisible(result))
    }
    files <- list.files(vocabulary_dir)
    stopifnot(setequal(files, paste0(toupper(required), ".csv")))
    for (table in required) {
      path <- file.path(vocabulary_dir, paste0(toupper(table), ".csv"))
      stopifnot(file.info(path)$size == expected[[table]]$bytes,
                digest::digest(file = path, algo = "sha256") == expected[[table]]$sha256)
    }
    result$input_fingerprints <- expected
    if (!is.null(expected$concept_synonym$r_parser_canonical_sha256)) {
      stage("synonym_parser_validation", {
        result$synonym_parser <- profile_synonyms()
        validate_synonym_profile()
      })
    }
    if (convert) {
      source <- jsonlite::fromJSON(file.path(dirname(output), "sql.json"), simplifyVector = FALSE)
      stopifnot(source$status == "PASS", length(source$synthetic_source$tables) == 18L,
                all(vapply(source$synthetic_source$tables, function(x) isTRUE(x$matched), logical(1))))
    }
    stage("cdm_schema", create_schema())
    gc(reset = TRUE)
    rJava::.jcall("HdaaBulkCopyEvidence", "V", "begin")
    instrumentation_active <- TRUE
    load_order <- c("concept", "concept_synonym", "vocabulary", "relationship",
                    "domain", "concept_class", "drug_strength",
                    "concept_relationship", "concept_ancestor")
    for (name in load_order) {
      stage(paste0("vocabulary_load_", name), {
        table <- read_vocabulary(name)
        conn <- DatabaseConnector::connect(connection_factory(TRUE))
        for (start in seq.int(1, nrow(table), by = 1000000)) {
          end <- min(nrow(table), start + 999999)
          DatabaseConnector::insertTable(
            conn, tableName = paste0(cdm_schema, ".", name), data = table[start:end, ],
            dropTableIfExists = FALSE, createTable = FALSE, bulkLoad = FALSE, progressBar = FALSE
          )
        }
        actual <- scalar(paste0("SELECT COUNT_BIG(*) FROM ", cdm_schema, ".", name))
        result$vocabulary[[name]] <- list(
          expected_rows = expected[[name]]$rows, actual_rows = actual,
          matched = actual == expected[[name]]$rows
        )
        save_result()
        stopifnot(actual == expected[[name]]$rows)
        DatabaseConnector::disconnect(conn)
        conn <- NULL
        rm(table)
        gc()
      })
    }
    counts <- rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
    instrumentation_active <- FALSE
    result$bulk <- list(entries = counts[1], completions = counts[2], fallbacks = counts[3])
    save_result()
    stopifnot(counts[1] > 0L, counts[1] == counts[2], counts[3] == 0L)
    conn <- DatabaseConnector::connect(connection_factory())
    stage("vocabulary_reconciliation", {
      for (table in required) {
        actual <- scalar(paste0("SELECT COUNT_BIG(*) FROM ", cdm_schema, ".", table))
        result$vocabulary[[table]] <- list(
          expected_rows = expected[[table]]$rows, actual_rows = actual,
          matched = actual == expected[[table]]$rows
        )
        save_result()
        stopifnot(actual == expected[[table]]$rows)
      }
    })
    DatabaseConnector::disconnect(conn)
    conn <- NULL
    if (convert) {
      stage("map_and_rollup", {
        capture.output(
          ETLSyntheaBuilder::CreateMapAndRollupTables(
            connectionDetails = connection_factory(), cdmSchema = cdm_schema,
            syntheaSchema = source_schema, cdmVersion = "5.4", syntheaVersion = "3.3.0"
          ),
          file = file.path(dirname(output), "map-and-rollup-log.txt")
        )
      })
      stage("event_conversion", {
        capture.output(
          ETLSyntheaBuilder::LoadEventTables(
            connectionDetails = connection_factory(), cdmSchema = cdm_schema,
            syntheaSchema = source_schema, cdmVersion = "5.4", syntheaVersion = "3.3.0",
            createIndices = TRUE, cdmSourceName = "HDAA Synthea synthetic training data",
            cdmSourceAbbreviation = "HDAA", cdmHolder = "HDAA workshop",
            cdmSourceDescription = "Fully synthetic Synthea 3.3.0 training records; not real patients."
          ),
          file = file.path(dirname(output), "event-conversion-log.txt")
        )
      })
      conn <- DatabaseConnector::connect(connection_factory())
      stage("clinical_core_validation", {
        tables <- c("person", "observation_period", "visit_occurrence", "visit_detail",
                    "condition_occurrence", "measurement", "observation", "drug_exposure",
                    "procedure_occurrence", "device_exposure", "death", "location", "care_site",
                    "provider", "payer_plan_period", "cost", "condition_era", "drug_era", "cdm_source")
        result$clinical_table_rows <- setNames(lapply(tables, function(table) {
          scalar(paste0("SELECT COUNT_BIG(*) FROM ", cdm_schema, ".", table))
        }), tables)
        source_people <- scalar(paste0("SELECT COUNT_BIG(*) FROM ", source_schema, ".patients"))
        checks <- list(
          person_count = result$clinical_table_rows$person == source_people,
          person_keys_unique = scalar(paste0("SELECT COUNT_BIG(*) - COUNT(DISTINCT person_id) FROM ",
                                            cdm_schema, ".person")) == 0,
          visits_present = result$clinical_table_rows$visit_occurrence > 0,
          visit_dates_ordered = scalar(paste0("SELECT COUNT_BIG(*) FROM ", cdm_schema,
            ".visit_occurrence WHERE visit_end_date < visit_start_date")) == 0
        )
        for (table in c("visit_occurrence", "condition_occurrence", "measurement", "drug_exposure")) {
          checks[[paste0(table, "_person_keys")]] <- scalar(paste0(
            "SELECT COUNT_BIG(*) FROM ", cdm_schema, ".", table, " e LEFT JOIN ",
            cdm_schema, ".person p ON p.person_id = e.person_id WHERE p.person_id IS NULL"
          )) == 0
        }
        source_hba1c <- scalar(paste0(
          "SELECT COUNT_BIG(*) FROM ", source_schema, ".observations WHERE CODE = '4548-4'"
        ))
        hba1c <- DatabaseConnector::querySql(conn, paste0(
          "SELECT COUNT_BIG(*) AS n, ",
          "SUM(CASE WHEN c.vocabulary_id = 'LOINC' AND c.concept_code = '4548-4' ",
          "AND c.standard_concept = 'S' THEN 0 ELSE 1 END) AS bad_concepts, ",
          "SUM(CASE WHEN m.value_as_number IS NOT NULL THEN 0 ELSE 1 END) AS missing_values, ",
          "SUM(CASE WHEN u.vocabulary_id = 'UCUM' AND u.concept_code = '%' ",
          "THEN 0 ELSE 1 END) AS bad_units FROM ", cdm_schema, ".measurement m ",
          "LEFT JOIN ", cdm_schema, ".concept c ON c.concept_id = m.measurement_concept_id ",
          "LEFT JOIN ", cdm_schema, ".concept u ON u.concept_id = m.unit_concept_id ",
          "WHERE m.measurement_source_value = '4548-4'"
        ))
        names(hba1c) <- tolower(names(hba1c))
        result$hba1c <- as.list(hba1c[1, ])
        result$hba1c$source_rows <- source_hba1c
        checks$hba1c_rows_preserved <- source_hba1c > 0 && hba1c$n == source_hba1c
        checks$hba1c_concepts <- hba1c$bad_concepts == 0
        checks$hba1c_numeric_values <- hba1c$missing_values == 0
        checks$hba1c_percent_units <- hba1c$bad_units == 0
        source_t2d <- scalar(paste0("SELECT COUNT(DISTINCT PATIENT) FROM ", source_schema,
                                  ".conditions WHERE CODE = '44054006'"))
        mapped_t2d <- scalar(paste0(
          "SELECT COUNT(DISTINCT e.person_id) FROM ", cdm_schema, ".condition_occurrence e JOIN ",
          cdm_schema, ".concept c ON c.concept_id = e.condition_concept_id ",
          "WHERE e.condition_source_value = '44054006' AND c.vocabulary_id = 'SNOMED' ",
          "AND c.concept_code = '44054006' AND c.standard_concept = 'S'"
        ))
        result$type2_diabetes <- list(source_patients = source_t2d, mapped_patients = mapped_t2d)
        checks$type2_diabetes_patients <- source_t2d > 0 && source_t2d == mapped_t2d
        result$core_checks <- checks
        result$clinical_readiness <- "CORE_GATES_PENDING"
        save_result()
        stopifnot(all(vapply(checks, isTRUE, logical(1))))
        result$clinical_readiness <- "CORE_GATES_PASSED_BROADER_REVIEW_REQUIRED"
      })
    }
    result$status <- "PASS"
    result$stage <- "complete"
    result$limitation <- paste(
      "Full vocabulary counts and actual bulk execution verified.",
      "Clinical core gates do not establish all mapping, financial or temporal fidelity.",
      "Existing vocabulary reference gaps and broader mapping exceptions remain for review.",
      "This is not Delta publication or a published workshop release."
    )
    save_result()
    invisible(result)
  }, error = function(error) {
    diagnostic <- conditionMessage(error)
    diagnostic <- gsub("eyJ[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+",
                       "[REDACTED]", diagnostic)
    diagnostic <- gsub("jdbc:sqlserver://[^[:space:]]+", "[REDACTED JDBC URL]", diagnostic)
    jsonlite::write_json(
      list(error = substr(diagnostic, 1, 4000),
           driver_exceptions = if (instrumentation_active) {
             rJava::.jcall("HdaaBulkCopyEvidence", "[S", "exceptions")
           } else character()),
      file.path(dirname(output), "omop-private-diagnostic.json"), auto_unbox = TRUE
    )
    result$status <<- "FAIL"
    result$error_class <<- class(error)[1]
    result$error <<- "OMOP build failed; details are confined to the hosted private diagnostic file."
    result$memory$failure <<- memory_snapshot()
    if (instrumentation_active) {
      counts <- rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
      instrumentation_active <<- FALSE
      result$bulk <<- list(entries = counts[1], completions = counts[2], fallbacks = counts[3])
    }
    save_result()
    stop("OMOP build failed; inspect omop.json stage and private hosted diagnostics.", call. = FALSE)
  })
}
