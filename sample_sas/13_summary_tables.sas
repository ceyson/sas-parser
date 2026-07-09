/*******************************************************************
 * 13_summary_tables.sas
 * Descriptive profiling: summary, means, freq, transpose.
 *******************************************************************/

proc summary data=work.study_dedup nway;
  class provider_id;
  var paid_amt allowed_amt claim_ratio;
  output out=work.provider_summary (drop=_type_ _freq_)
         sum=total_paid total_allowed mean=avg_ratio;
run;

proc means data=work.study_dedup n mean std min max;
  var paid_amt claim_ratio days_since_service;
run;

proc freq data=work.study_dedup;
  tables provider_state * high_paid_flag / out=work.freq_out;
run;

proc transpose data=work.provider_summary out=work.provider_wide;
  id provider_id;
  var total_paid;
run;
