output <- "/lakehouse/default/Files/r-compat/sql.json"
result <- list(status = "RUNNING", stage = "authenticate", paths = list())
sql_token <- NULL
conn <- NULL
callback_ready <- FALSE
instrumentation_active <- FALSE
save_result <- function() {
  jsonlite::write_json(result, output, auto_unbox = TRUE, pretty = TRUE)
}
save_result()

tryCatch({
  rJava::.jaddClassPath(c(
    file.path(Sys.getenv("DATABASECONNECTOR_JAR_FOLDER"), "mssql-jdbc-13.2.0.jre11.jar"),
    file.path(dirname(Sys.getenv("DATABASECONNECTOR_JAR_FOLDER")), "callback")
  ))
  refresh_sql_token <- function() {
    sql_token <<- notebookutils.credentials.getToken("https://database.windows.net/")
    stopifnot(is.character(sql_token), nchar(sql_token) > 100)
    payload <- strsplit(sql_token, ".", fixed = TRUE)[[1]][2]
    payload <- chartr("-_", "+/", payload)
    payload <- paste0(payload, strrep("=", (4 - nchar(payload) %% 4) %% 4))
    claims <- jsonlite::fromJSON(rawToChar(jsonlite::base64_dec(payload)))
    stopifnot(claims$tid == "__TENANT_ID__")
    rJava::.jcall("HdaaProbeTokenCallback", "V", "configure", sql_token,
                 rJava::.jlong(as.double(claims$exp) * 1000))
    callback_ready <<- TRUE
  }
  n <- 20000L
  keys <- seq_len(n)
  nullable <- keys %% 7L == 0L
  text <- rep(c("", "plain", "caf\u00e9", "\u0394\u03bf\u03ba\u03b9\u03bc\u03ae",
                "\u6f22\u5b57", "quote' and tab\t", "line\nbreak", "trailing "), length.out = n)
  text[nullable] <- NA_character_
  integers <- keys * -3L
  integers[nullable] <- NA_integer_
  amounts <- (keys - 10000L) / 4
  amounts[nullable] <- NA_real_
  dates <- as.Date("2024-02-20") + keys %% 366L
  dates[nullable] <- as.Date(NA)
  fixture <- data.frame(event_key = keys, integer_value = integers, amount = amounts,
                        event_date = dates, text_value = text)
  result$fixture_rows <- n
  result$fixture_bytes <- as.double(object.size(fixture))
  result$fixture_kind <- "Generated technical values only; no clinical or vocabulary rows."
  result$jdbc_version <- "13.2.0.jre11"
  save_result()

  for (optimized in c(FALSE, TRUE)) {
    label <- if (optimized) "bulk" else "ordinary"
    result$stage <- paste0(label, "_connect")
    save_result()
    refresh_sql_token()
    jdbc_url <- paste0(
      "__JDBC_URL__", ";accessTokenCallbackClass=HdaaProbeTokenCallback",
      ";useBulkCopyForBatchInsert=", tolower(as.character(optimized))
    )
    details <- DatabaseConnector::createConnectionDetails(
      dbms = "sql server", connectionString = jdbc_url,
      pathToDriver = Sys.getenv("DATABASECONNECTOR_JAR_FOLDER")
    )
    conn <- DatabaseConnector::connect(details)
    table <- paste0("dbo.hdaa_loading_", label)
    DatabaseConnector::executeSql(conn, paste0(
      "CREATE TABLE ", table, " (event_key INT NOT NULL PRIMARY KEY, ",
      "integer_value INT NULL, amount DECIMAL(18,4) NULL, event_date DATE NULL, ",
      "text_value NVARCHAR(100) NULL);"
    ))
    result$stage <- paste0(label, "_insert")
    save_result()
    gc(reset = TRUE)
    rJava::.jcall("HdaaBulkCopyEvidence", "V", "begin")
    instrumentation_active <- TRUE
    started <- proc.time()[["elapsed"]]
    DatabaseConnector::insertTable(
      connection = conn, tableName = table, data = fixture,
      dropTableIfExists = FALSE, createTable = FALSE, bulkLoad = FALSE,
      progressBar = FALSE
    )
    elapsed <- proc.time()[["elapsed"]] - started
    counts <- rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
    instrumentation_active <- FALSE
    memory <- gc()
    result$paths[[label]] <- list(
      elapsed_seconds = unname(elapsed),
      rows_per_second = unname(n / elapsed),
      r_gc_peak_mb = sum(memory[, 6]),
      bulk_entries = counts[1], bulk_completions = counts[2], fallbacks = counts[3]
    )
    result$stage <- paste0(label, "_verify")
    save_result()
    actual <- DatabaseConnector::querySql(
      conn, paste0("SELECT event_key, integer_value, amount, event_date, text_value FROM ",
                   table, " ORDER BY event_key")
    )
    names(actual) <- tolower(names(actual))
    equal_nullable <- function(left, right) {
      identical(is.na(left), is.na(right)) &&
        all(left[!is.na(left)] == right[!is.na(right)])
    }
    checks <- list(
      row_count = nrow(actual) == n,
      keys = identical(as.integer(actual$event_key), keys),
      integers_and_nulls = equal_nullable(as.integer(actual$integer_value), integers),
      decimals_and_nulls = equal_nullable(as.numeric(actual$amount), amounts),
      dates_and_nulls = equal_nullable(as.Date(actual$event_date), dates),
      unicode_empty_and_nulls = equal_nullable(as.character(actual$text_value), text),
      no_fallback = counts[3] == 0L,
      actual_bulk_path = if (optimized) {
        counts[1] > 0L && counts[1] == counts[2]
      } else {
        counts[1] == 0L && counts[2] == 0L
      }
    )
    result$paths[[label]]$checks <- checks
    save_result()
    stopifnot(all(unlist(checks)))
    DatabaseConnector::disconnect(conn)
    conn <- NULL
  }
  result$speedup <- result$paths$ordinary$elapsed_seconds / result$paths$bulk$elapsed_seconds
  expected <- jsonlite::fromJSON("/lakehouse/default/Files/r-compat/source-expected.json")
  if (length(expected) > 0L) {
    result$source_input_fingerprints <- setNames(lapply(names(expected), function(table) {
      stopifnot(grepl("^[a-z_]+$", table))
      path <- file.path("/lakehouse/default/Files/r-compat/synthea", paste0(table, ".csv"))
      list(sha256 = digest::digest(file = path, algo = "sha256"), bytes = file.info(path)$size)
    }), names(expected))
    result$stage <- "synthetic_source_schema"
    save_result()
    refresh_sql_token()
    source_jdbc_url <- sub(
      "useBulkCopyForBatchInsert=true", "useBulkCopyForBatchInsert=false",
      jdbc_url, fixed = TRUE
    )
    source_details <- DatabaseConnector::createConnectionDetails(
      dbms = "sql server", connectionString = source_jdbc_url,
      pathToDriver = Sys.getenv("DATABASECONNECTOR_JAR_FOLDER")
    )
    conn <- DatabaseConnector::connect(source_details)
    DatabaseConnector::executeSql(conn, "CREATE SCHEMA native;")
    ETLSyntheaBuilder::CreateSyntheaTables(
      connectionDetails = source_details, syntheaSchema = "native", syntheaVersion = "3.3.0"
    )
    source_probe <- data.table::fread(
      "/lakehouse/default/Files/r-compat/synthea/claims_transactions.csv", nrows = 10000L
    )
    temporal_columns <- intersect(c("FROMDATE", "TODATE"), names(source_probe))
    result$source_temporal_classes <- lapply(source_probe[, ..temporal_columns], class)
    rm(source_probe)
    result$stage <- "synthetic_source_load"
    save_result()
    rJava::.jcall("HdaaBulkCopyEvidence", "V", "begin")
    instrumentation_active <- TRUE
    started <- proc.time()[["elapsed"]]
    capture.output(
      ETLSyntheaBuilder::LoadSyntheaTables(
        connectionDetails = source_details, syntheaSchema = "native",
        syntheaFileLoc = "/lakehouse/default/Files/r-compat/synthea", bulkLoad = FALSE
      ),
      file = "/lakehouse/default/Files/r-compat/source-loading-log.txt"
    )
    elapsed <- proc.time()[["elapsed"]] - started
    counts <- rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
    instrumentation_active <- FALSE
    result$synthetic_source <- list(
      elapsed_seconds = unname(elapsed), tables = list(),
      insertion_strategy = "Explicit ordinary parameterized batches; source bulk-copy disabled.",
      bulk_entries = counts[1], bulk_completions = counts[2], fallbacks = counts[3]
    )
    result$stage <- "synthetic_source_verify"
    save_result()
    for (table in names(expected)) {
      stopifnot(grepl("^[a-z_]+$", table))
      actual_rows <- DatabaseConnector::querySql(
        conn, paste0("SELECT COUNT_BIG(*) AS n FROM native.", table)
      )[[1]][1]
      result$synthetic_source$tables[[table]] <- list(
        expected_rows = expected[[table]], actual_rows = as.double(actual_rows),
        matched = actual_rows == expected[[table]]
      )
      save_result()
      stopifnot(actual_rows == expected[[table]])
    }
    stopifnot(counts[1] == 0L, counts[2] == 0L, counts[3] == 0L)
    DatabaseConnector::disconnect(conn)
    conn <- NULL
  }
  result$status <- "PASS"
  result$stage <- "complete"
  result$limitation <- paste(
    "Loading fidelity and actual JDBC bulk-path use, plus optional synthetic source row counts only.",
    "Does not prove full vocabulary throughput, whole-table R memory, clinical ETL or Delta publication."
  )
  save_result()
}, error = function(error) {
  result$status <<- "FAIL"
  result$error_class <<- class(error)[1]
  diagnostic <- conditionMessage(error)
  if (!is.null(sql_token)) {
    diagnostic <- gsub(sql_token, "[REDACTED]", diagnostic, fixed = TRUE)
  }
  result$error <<- substr(diagnostic, 1, 1500)
  if (instrumentation_active) {
    result$driver_exceptions <<- rJava::.jcall("HdaaBulkCopyEvidence", "[S", "exceptions")
  }
  source_log <- "/lakehouse/default/Files/r-compat/source-loading-log.txt"
  if (file.exists(source_log)) {
    result$source_tables_attempted <<- grep("^Loading: ", readLines(source_log, warn = FALSE), value = TRUE)
  }
  save_result()
  stop("Fabric SQL loading probe failed; inspect stage and checks in the aggregate report.",
       call. = FALSE)
}, finally = {
  if (instrumentation_active) rJava::.jcall("HdaaBulkCopyEvidence", "[I", "end")
  if (!is.null(conn)) DatabaseConnector::disconnect(conn)
  if (callback_ready) rJava::.jcall("HdaaProbeTokenCallback", "V", "clear")
  sql_token <- NULL
})
