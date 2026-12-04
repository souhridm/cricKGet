#!/bin/sh
# Download Cricsheet's IPL and men's international ball-by-ball zips and the people register into data/raw/.
set -e
cd "$(dirname "$0")/../data/raw"
curl -fsSLO https://cricsheet.org/downloads/ipl_json.zip
curl -fsSLO https://cricsheet.org/register/people.csv
rm -rf ipl && mkdir ipl && unzip -q ipl_json.zip -d ipl
for z in t20s_male_json odis_male_json tests_male_json; do
  curl -fsSLO "https://cricsheet.org/downloads/$z.zip"
  rm -rf "intl/$z" && mkdir -p "intl/$z" && unzip -q "$z.zip" -d "intl/$z"
done
