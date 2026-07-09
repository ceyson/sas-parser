/*******************************************************************
 * 10_feature_engineering_ratios.sas
 * Ratio and arithmetic features.
 *******************************************************************/

data work.claims_ratios;
  set work.claims_flags;
  claim_ratio = paid_amt / allowed_amt;
  denial_amt = allowed_amt - paid_amt;
  paid_pct = 100 * (paid_amt / allowed_amt);
  if allowed_amt = 0 then claim_ratio = .;
run;
