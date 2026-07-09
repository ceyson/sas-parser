/*******************************************************************
 * 06_import_external_file.sas
 * Import an external CSV feed and a fixed-width infile.
 *******************************************************************/

proc import datafile="&extract_path."
  out=work.external_feed
  dbms=csv
  replace;
  getnames=yes;
run;

filename rawfeed "/network/project/claims_analytics/input/members.dat";

data work.members_raw;
  infile rawfeed dlm=',' dsd firstobs=2;
  input member_id $ member_state $ enroll_date : date9. age;
run;
