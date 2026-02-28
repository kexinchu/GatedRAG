#!/bin/bash

python -m src.runtests --test mot1 --dataset hotpotqa --n 200 --backend local
python -m src.runtests --test mot2 --dataset hotpotqa --n 200 --backend local
python -m src.runtests --test mot3 --dataset hotpotqa --n 200 --backend local