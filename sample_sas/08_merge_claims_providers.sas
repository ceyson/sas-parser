/*******************************************************************
 * 08_merge_claims_providers.sas
 * DATA step merge (join + population filter via in= flag).
 *******************************************************************/

proc sort data=work.claims_clean; by provider_id; run;
proc sort data=work.providers_raw; by provider_id; run;

data work.claims_providers;
  merge work.claims_clean(in=a)
        work.providers_raw(in=b keep=provider_id provider_name provider_state);
  by provider_id;
  if a;
run;
