/*******************************************************************
 * 17_validation_checks.sas
 * QA / validation logic.
 *******************************************************************/

proc compare base=work.claims_raw compare=work.claims_clean;
run;

proc freq data=work.study_dedup;
  tables claim_id / noprint out=work.dup_check;
run;

data _null_;
  set work.dup_check;
  if count > 1 then put "ERROR: duplicate claim_id found " claim_id=;
run;

proc sql;
  select count(*) into :row_count from work.provider_scores;
quit;

%macro check_rows;
  %if &row_count. = 0 %then %do;
    %put ERROR: provider_scores is empty;
    %abort;
  %end;
%mend check_rows;

%check_rows;
