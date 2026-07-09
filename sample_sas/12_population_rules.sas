/*******************************************************************
 * 12_population_rules.sas
 * Population / eligibility / exclusion rules and dedup.
 *******************************************************************/

data work.study_population;
  set work.claims_dates;
  where claim_date >= intnx('month', today(), -&lookback_days., 'same');
  if provider_state ne 'XX';
  if age >= 18;
  if paid_amt > 0;
run;

proc sort data=work.study_population nodupkey out=work.study_dedup;
  by claim_id;
run;
