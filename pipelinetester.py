
import subprocess
import sys


"""
    This small program is used to run multiple different instructions sets to compare the performance of hazard on the architecture
    We have a baseline, one with load use hazard, one with a control hazard and the original hex_inst from Assignment 5 
    
    it was written with the three pillars in mind: pain agony and suffering :^) took so long" 
    
    
    Anyway the main idea is that this program runs hazarddetector.py on each of the instruction sets and collects the total cycles,
    load use stalls and total stalls for each of them and then gives it to us nice and pretty
"""
#test programs to run in the simulator (assumes they are in the same directory as this script)
test_programs = [
    ("Baseline" , "baseline.txt"),
    ("Load-Use Hazard", "load_use_hazard.txt"),
    ("Control Hazard", "control_hazard.txt"),
    ("Heavy-Load Use Hazard", "heavy_load_use_hazard.txt"),
    ("Heavy-Control Hazard", "heavy_control_hazard.txt"),
    ("Assignment inst", "hex_inst.txt")
] 

# run the sim on each program to collect the results of each hazard detection outcome
# but first, empty sim outputs if they exist to avoid confusion with old results
# and then we just start filling it up with the data

simulator_outputs =[]
for name, program in test_programs: 
    # stuff those nerds into the simulator to get the output using f-strings below
    result = subprocess.run([sys.executable, "hazarddetector.py", program], capture_output=True, text=True)
    output = result.stdout.strip()
    
    # parse the output to get the total cycles, load use stalls and total stalls
    data = {}
    
    for line in output.splitlines():
        if "cycles" in line:
            data["cycles"] = int(line.split("=")[1].strip())
        elif "load use stalls" in line:
            data["load_use_stalls"] = int(line.split("=")[1].strip())
        elif "total stalls" in line:
            data["total_stalls"] = int(line.split("=")[1].strip())
        elif "control stalls" in line:
            data["control_stalls"] = int(line.split("=")[1].strip())
        elif "forwarding count" in line:
            data["forwarding_count"] = int(line.split("=")[1].strip())
    
        elif "pipeline_cpi" in line:
            data["pipeline_cpi"] = float(line.split("=")[1].strip())

    # append the results to the simulator outputs list
    simulator_outputs.append((name, data.get("cycles", 0), data.get("load_use_stalls", 0), data.get("total_stalls", 0), data.get("pipeline_cpi", 0.0), data.get("control_stalls", 0), data.get("forwarding_count", 0)))
# print the results in a nice format; gives out which program it was, total cycles, load use stalls and total stalls 
print(f"{'Test Program':<20} {'Total Cycles':<15} {'Load Use Stalls':<20} {'Total Stalls':<15} {'Control Stalls':<15} {'Forwarding Count':<15} {'Pipeline CPI':<15}")

for name, total_cycles, load_use_stalls, total_stalls, pipeline_cpi, control_stalls, forwarding_count in simulator_outputs:
    print(f"{name:<20} {total_cycles:<15} {load_use_stalls:<20} {total_stalls:<15} {control_stalls:<15} {forwarding_count:<15} {pipeline_cpi:<15}")
    



    