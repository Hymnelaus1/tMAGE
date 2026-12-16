source ~/tmagev3/config/env.sh
cd ~/tmagev3/validation/port130/fco
python3 mk.py $1 && cd $1 && hspice tb_op.sp -o tb_op >tb_op.out 2>&1; python3 ../optab.py tb_op.lis; grep -E "^\+0:vout|vcm[12] " tb_op.lis | head -3
