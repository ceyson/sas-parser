/*******************************************************************
 * 02_macro_variables.sas
 * Macro variable definitions used across the pipeline.
 *******************************************************************/

%let year = 2024;
%let prior_year = 2023;
%let tbl = claims_&year.;
%let lookback_days = 365;
%let min_paid = 0;
%let high_paid_threshold = 10000;
%let target_states = 'NY','NJ','PA';
%let extract_path = /network/project/claims_analytics/input/external_feed.csv;
%let start_date = 01JAN2024;
%let out_lib = out;
