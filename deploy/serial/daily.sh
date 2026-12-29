#!/bin/sh
# Called under a single host lock. Keep delivery in the same critical section.
set -eu
job=$1
shift
case "$job" in
    stock2|breakout) ;;
    *) exit 64 ;;
esac
echo "batch=$job phase=compute"
"$@"
day=$(/bin/date +%F)
echo "batch=$job phase=deliver day=$day"
case "$job" in
    stock2)
        /usr/bin/rsync -e "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10" "/var/lib/d8q/stock2/daily/summary/$day.json.gz" root@111.228.13.110:/var/lib/d8q/accounts/stock2-001/daily/
        file="/var/lib/d8q/stock2/daily/forward/$day.json.gz"
        test -f "$file"
        /usr/bin/rsync -e "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10" "$file" root@111.228.13.110:/var/lib/d8q/accounts/stock2-001/forward/
        ;;
    breakout)
        /usr/bin/setfacl -m u:ecs-assist-user:r "/var/lib/d8q/breakout/forward/$day.json"
        /usr/bin/rsync -a '--include=*.json' '--exclude=*' /var/lib/d8q/breakout/forward/ "${BREAKOUT_INBOX:?missing breakout inbox}"
        ;;
esac
echo "batch=$job phase=done"
