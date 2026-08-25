#!/usr/bin/env bash
#
# Double-click this file in Finder to run the LA County scraper.
# (It just calls run.sh --source la_county and keeps the window open.)

# Always work from the folder this file lives in, no matter where it's launched.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

"./run.sh" --source la_county
STATUS=$?

echo ""
if [ $STATUS -eq 0 ]; then
    echo "✅ Done. Leads written to: $DIR/leads_la_county.csv"
else
    echo "❌ Something went wrong (exit code $STATUS). See messages above."
fi
echo ""
echo "You can close this window."
# Keep the Terminal window open so the user can read the output.
read -n 1 -s -r -p "Press any key to close..."
echo ""
