/*******************************************************************
 * 00_setup.sas
 * Project setup / options. Apparent config/entry candidate.
 *******************************************************************/

options mprint mlogic symbolgen compress=yes;
options nofmterr;

* legacy setup line - single line comment style;
%let project_root = /network/project/claims_analytics;
%let run_date = 20240101;

/* Establish a global option for validation */
%let strict_mode = Y;
