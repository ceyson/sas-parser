/*******************************************************************
 * 18_cleanup.sas
 * Cleanup work datasets.
 *******************************************************************/

proc datasets library=work nolist;
  delete claims_raw claims_clean claims_flags claims_ratios claims_dates;
quit;

proc contents data=out.provider_scores_final;
run;
