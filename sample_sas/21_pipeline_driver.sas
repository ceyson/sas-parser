/*******************************************************************
 * 21_pipeline_driver.sas
 * Driver that %includes the pipeline steps in order.
 *******************************************************************/

%include "/network/project/claims_analytics/code/00_setup.sas";
%include "/network/project/claims_analytics/code/01_libnames.sas";
%include "/network/project/claims_analytics/code/02_macro_variables.sas";
%include "/network/project/claims_analytics/code/20_macro_library.sas";

%include "04_extract_claims_sql.sas";
%include "07_clean_claims_datastep.sas";
%include "08_merge_claims_providers.sas";

/* call reusable macros */
%extract_year(tbl=claims, yr=&year.);
%summarize(ds=work.study_dedup, byvar=provider_state, var=paid_amt);

%include "&project_root./code/16_exports.sas";
