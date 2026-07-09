/*******************************************************************
 * 20_macro_library.sas
 * Reusable macro definitions.
 *******************************************************************/

%macro make_flag(invar=, threshold=, outvar=);
  if &invar. > &threshold. then &outvar. = 1;
  else &outvar. = 0;
%mend make_flag;

%macro extract_year(tbl=, yr=);
  data work.&tbl._&yr.;
    set src.&tbl.(where=(year(claim_date) = &yr.));
  run;
%mend extract_year;

%macro summarize(ds=, byvar=, var=);
  proc means data=&ds. n mean sum;
    class &byvar.;
    var &var.;
  run;
%mend summarize;
