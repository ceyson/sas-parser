/*******************************************************************
 * 16_exports.sas
 * Final exports: xlsx, csv, ODS output.
 *******************************************************************/

proc export data=work.provider_scores
  outfile="/network/project/claims_analytics/output/provider_scores.xlsx"
  dbms=xlsx
  replace;
run;

proc export data=work.provider_summary
  outfile="/network/project/claims_analytics/output/provider_summary.csv"
  dbms=csv
  replace;
run;

ods pdf file="/network/project/claims_analytics/output/report.pdf";
proc report data=work.provider_scores nowd;
  column provider_id pred_prob risk_decile high_risk_flag;
  define provider_id / group;
run;
ods pdf close;

data out.provider_scores_final;
  set work.provider_scores;
run;
