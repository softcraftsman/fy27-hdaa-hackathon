options(repos = c(CRAN = "https://cloud.r-project.org"), timeout = 180)
output <- "/lakehouse/default/Files/r-compat/packages.json"
library_dir <- Sys.getenv("HDAA_R_LIB", file.path(tempdir(), "hdaa-r-libraries"))
dir.create(library_dir, recursive = TRUE, showWarnings = FALSE)
.libPaths(c(library_dir, .libPaths()))
if (!requireNamespace("jsonlite", quietly = TRUE)) {
  install.packages("jsonlite", lib = library_dir)
}
stopifnot(requireNamespace("jsonlite", quietly = TRUE))

result <- list(status = "RUNNING", stage = "runtime", r_version = R.version.string)
save_result <- function() {
  jsonlite::write_json(result, output, auto_unbox = TRUE, pretty = TRUE)
}
save_result()

tryCatch({
  packages <- c("remotes", "SqlRender", "DatabaseConnector", "CommonDataModel", "ETLSyntheaBuilder")
  result$initial_packages <- setNames(
    lapply(packages, function(name) {
      if (requireNamespace(name, quietly = TRUE)) as.character(packageVersion(name)) else "MISSING"
    }), packages
  )
  result$stage <- "install_remotes"
  save_result()
  if (!requireNamespace("remotes", quietly = TRUE)) {
    install.packages("remotes", lib = library_dir)
  }
  stopifnot(requireNamespace("remotes", quietly = TRUE))

  result$stage <- "install_rjava"
  result$rjava_configuration <- "--disable-jri"
  save_result()
  if (!requireNamespace("rJava", quietly = TRUE)) {
    install.packages(
      "https://cloud.r-project.org/src/contrib/rJava_1.0-18.tar.gz",
      lib = library_dir, repos = NULL, type = "source",
      configure.args = "--disable-jri"
    )
  }
  stopifnot(requireNamespace("rJava", quietly = TRUE))

  result$stage <- "install_database_connector"
  save_result()
  remotes::install_github(
    "OHDSI/DatabaseConnector@68ef37d156daa729b9539d500aa4475a831e1a22",
    lib = library_dir, dependencies = NA, upgrade = "never", build_vignettes = FALSE
  )
  stopifnot(requireNamespace("DatabaseConnector", quietly = TRUE))

  result$stage <- "install_common_data_model"
  save_result()
  remotes::install_github(
    "OHDSI/CommonDataModel@f6d2738a40af64a8c0dddf23d56680ac29edb52f",
    lib = library_dir, dependencies = NA, upgrade = "never", build_vignettes = FALSE
  )
  stopifnot(requireNamespace("CommonDataModel", quietly = TRUE))

  result$stage <- "install_etl_synthea"
  save_result()
  remotes::install_github(
    "OHDSI/ETL-Synthea@9ee6eb1b933c70af7b80711332aa92327af1f7c5",
    lib = library_dir, dependencies = NA, upgrade = "never", build_vignettes = FALSE
  )
  stopifnot(requireNamespace("ETLSyntheaBuilder", quietly = TRUE))
  result$packages <- setNames(
    lapply(c(packages, "rJava"), function(name) as.character(packageVersion(name))),
    c(packages, "rJava")
  )

  result$stage <- "jvm_and_sql_render"
  save_result()
  rJava::.jinit()
  result$java_version <- rJava::.jcall("java/lang/System", "S", "getProperty", "java.version")
  rendered <- SqlRender::render("SELECT @probe_value AS probe_value;", probe_value = 7)
  translated <- SqlRender::translate(rendered, targetDialect = "sql server")
  stopifnot(nchar(translated) > 0, "5.4" %in% CommonDataModel::listSupportedVersions())
  result$sql_server_render <- "PASS"

  result$stage <- "converter_ddl_generation"
  save_result()
  driver_dir <- file.path(library_dir, "jdbc")
  dir.create(driver_dir, showWarnings = FALSE)
  driver_jar <- file.path(driver_dir, "mssql-jdbc-13.2.0.jre11.jar")
  download.file(
    paste0("https://repo.maven.apache.org/maven2/com/microsoft/sqlserver/mssql-jdbc/",
           "13.2.0.jre11/mssql-jdbc-13.2.0.jre11.jar"),
    driver_jar, mode = "wb", quiet = TRUE
  )
  driver_sha256 <- digest::digest(file = driver_jar, algo = "sha256")
  stopifnot(driver_sha256 == "ba70825e289963260772daa4d4f0ad5c8e10ef62cea7e6b5bfd3c56402486a1e")
  result$jdbc_driver <- basename(driver_jar)
  result$jdbc_sha256 <- driver_sha256
  Sys.setenv(DATABASECONNECTOR_JAR_FOLDER = driver_dir)
  ddl_dir <- file.path(tempdir(), "hdaa-cdm-ddl")
  connection_details <- DatabaseConnector::createConnectionDetails(
    dbms = "sql server", server = "not-connected/technical_probe", pathToDriver = driver_dir
  )
  ETLSyntheaBuilder::CreateCDMTables(
    connectionDetails = connection_details, cdmSchema = "technical_probe.cdm",
    cdmVersion = "5.4", outputFolder = ddl_dir, sqlOnly = TRUE
  )
  result$generated_ddl_files <- basename(list.files(ddl_dir, recursive = TRUE))
  stopifnot(length(result$generated_ddl_files) > 0)
  source_ddl <- system.file(
    "sql/sql_server/synthea_version/v330/create_synthea_tables.sql",
    package = "ETLSyntheaBuilder"
  )
  stopifnot(file.exists(source_ddl))
  result$synthea_330_ddl_present <- TRUE
  result$status <- "PASS"
  result$stage <- "complete"
  save_result()
}, error = function(error) {
  result$status <<- "FAIL"
  result$error <<- conditionMessage(error)
  save_result()
  stop("OHDSI R compatibility probe failed; see technical package result.", call. = FALSE)
})
