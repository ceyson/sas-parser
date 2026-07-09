/*******************************************************************
 * 11_feature_engineering_dates.sas
 * Date-difference and date-window features.
 *******************************************************************/

data work.claims_dates;
  set work.claims_ratios;
  days_since_service = intck('day', service_date, today());
  months_since_claim = intck('month', claim_date, today());
  service_year = year(service_date);
  recent_window_flag = (claim_date >= intnx('month', today(), -12, 'same'));
run;
