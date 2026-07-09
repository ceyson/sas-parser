/*******************************************************************
 * 01_libnames.sas
 * Library assignments: database, filesystem, work.
 *******************************************************************/

libname src oracle schema=CLAIMS path="ORAPROD" user=svc_reader password="secret123";
libname ref odbc dsn=REFDATA schema=dbo;
libname out "/network/project/claims_analytics/output";
libname stage "/network/project/claims_analytics/stage";
libname temp work;

* an ambiguous libname using a macro variable for the path;
libname arch "&project_root./archive";
