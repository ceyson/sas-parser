/*******************************************************************
 * 14_regression_example.sas
 * Statistical modeling: logistic + linear regression.
 *******************************************************************/

proc logistic data=work.study_dedup;
  class provider_state / param=ref;
  model high_paid_flag(event='1') = claim_ratio days_since_service age
        / selection=stepwise;
  weight member_weight;
  output out=work.scored_logistic p=pred_prob;
run;

proc reg data=work.study_dedup;
  model paid_amt = allowed_amt days_since_service;
run;
quit;
