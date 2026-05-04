# Pipeline Hazard Detection 

This is a RV32I simulator in python that detects, measures, and analyzes pipeline hazards and their performance impact depending on the given instruction set. Two programs are present in the repo - hazarddetection.py and pipelinetester.py (hazarddetection.py was modified from the original completed Assignment 5 homework.)

---

## Overview

This project extends a RISC-V 32-bit pipelined CPU simulator to model and measure pipeline hazards. Using a pipeline (IF/ID → ID/EX → EX/MEM → MEM → WB) it has forwarding, and adds explicit hazard detection, stall insertion, and CPI measurement on top. The goal is to show how different hazard patterns affect pipeline performance, measured through CPI (Cycles Per Instruction).


## Files in this repo 

```
hazarddetector.py       — main pipeline simulator with hazard detection
pipelinetester.py       — runs all test programs and prints comparison table

Instruction sets 

baseline.txt            — no hazards
load_use_hazard.txt     — isolated load-use stall
control_hazard.txt      — isolated control hazard
heavy_load_use_hazard.txt — back-to-back load-use stalls
heavy_control_hazard.txt  — multiple taken branches
hex_inst.txt            — original Assignment 5 

in each instruction set, all txt files contain 31 instructions to match the lenght of assingment 5 to compare and contrast Cycles per Instruction 
```

---

## How to Run

**Single set:**
```
python hazarddetector.py baseline.txt
```

**All sets with comparison table:**
```
python pipelinetester.py
```

---

## Example Output

Single run:
```
HALT
cycles = 34
total instructions = 31
load use stalls = 0
control stalls = 0
total stalls = 0
forwarding count = 4
pipeline_cpi = 1.12903
```

Comparison table (example taken from result.txt):
```
Test Program          Total Cycles  Load Use Stalls  Total Stalls  Control Stalls  Forwarding Count  Pipeline CPI 
Baseline              34            0                0             0               4                 1.12903
Load-Use Hazard       36            2                2             0               5                 1.19355
Control Hazard        35            0                1             1               2                 1.2
Heavy-Load Use Hazard 37            3                3             0               8                 1.22581
Heavy-Control Hazard  36            0                2             2               4                 1.27586
Assignment inst       39            2                5             0               10                1.42857
```

---


## How to Add Your Own Test Program
1. Write your instruction set normally (add x1, x2 etc) 
2. Copy it into the RISC-V assembler on Venus (https://venus.cs61c.org)
3. On build, copy the given hex values 
4. Save as a `.txt` file in the folder
5. Add an entry to the `test_programs` list in `pipelinetester.py`
6. Run `python pipelinetester.py`
