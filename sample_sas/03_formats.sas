/*******************************************************************
 * 03_formats.sas
 * PROC FORMAT definitions encoding business logic.
 *******************************************************************/

proc format;
  value paidgrp
    low - 0    = 'ZERO'
    0 < - 1000 = 'LOW'
    1000 < - 10000 = 'MED'
    10000 < - high = 'HIGH';

  value $state_region
    'NY','NJ','PA' = 'NORTHEAST'
    'CA','OR','WA' = 'WEST'
    other = 'OTHER';

  value riskflag
    0 = 'NO'
    1 = 'YES';
run;

filename mailout email "analytics-team@example.com";
