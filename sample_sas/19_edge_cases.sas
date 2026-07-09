/*******************************************************************
 * 19_edge_cases.sas
 * Intentionally ambiguous / malformed constructs to test warnings.
 *******************************************************************/

/* unresolved macro variable - never defined */
data work.edge_one;
  set src.&undefined_tbl.;
  hardcoded = 42;
run;

* statement missing terminating run - block boundary ambiguity;
data work.edge_two;
  set work.edge_one;
  x = paid_amt * ;   /* incomplete expression */

/* local drive path - risk */
libname localx "C:\Users\analyst\Desktop\temp";

proc sql;
  create table work.edge_three as
  select * from work.edge_one a, work.edge_two b
  where a.claim_id = b.claim_id;
quit;

%some_undefined_macro(arg1=1, arg2=foo);
