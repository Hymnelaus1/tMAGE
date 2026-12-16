source ~/tmagev3/config/env.sh
cd ~/tmagev3/validation/port130/fco/$1 || exit 1
for t in "${@:2}"; do hspice $t.sp -o $t >$t.out 2>&1; done
