/*******************************************************************
 * 04_extract_claims_sql.sas
 * Extract claims from source DB via PROC SQL with joins + aliases.
 *******************************************************************/

proc sql;
  create table work.claims_raw as
  select c.claim_id,
         c.provider_id,
         c.member_id,
         c.paid_amt,
         c.allowed_amt,
         c.claim_date,
         c.service_date,
         p.provider_name,
         p.provider_state
  from src.claims as c
  left join src.providers as p
    on c.provider_id = p.provider_id
  where c.paid_amt > &min_paid.
    and c.claim_date >= "&start_date."d
  order by c.provider_id, c.claim_date;
quit;
