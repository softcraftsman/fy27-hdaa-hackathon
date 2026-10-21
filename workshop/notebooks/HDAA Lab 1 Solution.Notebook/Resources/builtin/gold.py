"""Participant-facing import shim for the self-contained bootstrap Gold module."""

try:
    from hdaa_gold import (AS_OF, CONTRACT_VERSION, OUTPUTS, SOURCE_COLUMNS,
                           age_on, build_gold, inpatient_episodes, latest_hba1c,
                           model_contract, namespace, readmission_flags,
                           sql_contract, validate_manifest)
except ModuleNotFoundError as error:
    if error.name != "hdaa_gold":
        raise
    from tools.hdaa_gold import (AS_OF, CONTRACT_VERSION, OUTPUTS, SOURCE_COLUMNS,
                                 age_on, build_gold, inpatient_episodes, latest_hba1c,
                                 model_contract, namespace, readmission_flags,
                                 sql_contract, validate_manifest)
