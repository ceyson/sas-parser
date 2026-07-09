/*******************************************************************
 * 15_rank_score_example.sas
 * Scoring / ranking procedures.
 *******************************************************************/

proc rank data=work.scored_logistic out=work.scored_ranked groups=10 descending;
  var pred_prob;
  ranks risk_decile;
run;

proc score data=work.study_dedup score=work.reg_coeffs out=work.scored_reg type=parms;
  var allowed_amt days_since_service;
run;

data work.provider_scores;
  set work.scored_ranked;
  if risk_decile >= 8 then high_risk_flag = 1;
  else high_risk_flag = 0;
run;
