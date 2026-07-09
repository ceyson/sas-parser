/*******************************************************************
 * 09_feature_engineering_flags.sas
 * Flag features, threshold flags, code-list membership.
 *******************************************************************/

data work.claims_flags;
  set work.claims_providers;
  if paid_amt > &high_paid_threshold. then high_paid_flag = 1;
  else high_paid_flag = 0;

  if provider_state in ('NY','NJ','PA') then northeast_flag = 1;
  else northeast_flag = 0;

  if dx_code in ('A123','B456','C789') then chronic_flag = 1;
  else chronic_flag = 0;

  reviewed_flag = (allowed_amt > 5000);
run;
