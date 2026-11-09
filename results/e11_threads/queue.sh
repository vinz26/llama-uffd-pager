#!/bin/bash
# Wait for E9 to finish, then run E10 (prompts) and E11 (threads), one after the other.
R=/mnt/ncsudrive/v/vbhujle/OS_project/results
while pgrep -f "bash e9.sh" >/dev/null; do sleep 20; done
echo "E9 finished $(date)"
cd $R/e10_prompts && bash e10.sh > e10.log 2>&1 < /dev/null
cd $R/e11_threads && bash e11.sh > e11.log 2>&1 < /dev/null
echo "queue finished $(date)"
