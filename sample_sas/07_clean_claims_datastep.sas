/*******************************************************************
 * 07_clean_claims_datastep.sas
 * Clean claims: keep/drop/rename, where option, filters.
 *******************************************************************/

data work.claims_clean;
  set work.claims_raw(keep=claim_id provider_id member_id paid_amt
                           allowed_amt claim_date service_date
                      where=(paid_amt > 0));
  length claim_status $10;
  if allowed_amt = . then delete;
  if paid_amt < 0 then delete;
  claim_status = 'CLEAN';
  label paid_amt = 'Paid Amount (USD)'
        allowed_amt = 'Allowed Amount (USD)';
  format claim_date service_date date9.;
run;
