/*******************************************************************
 * 05_extract_providers_sql.sas
 * Provider extract with nested subquery and select star (risk).
 *******************************************************************/

proc sql;
  create table work.providers_raw as
  select *
  from src.providers
  where provider_state in (&target_states.);

  create table work.provider_counts as
  select provider_id,
         count(*) as claim_count,
         sum(paid_amt) as total_paid
  from work.claims_raw
  group by provider_id
  having count(*) >= 5;
quit;
