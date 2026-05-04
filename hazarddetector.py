""""
Pipeline model requirements:
- Pipeline registers: IF/ID, ID/EX, EX/MEM, MEM/WB
- Forwarding into EX stage from:
    - EX/MEM (when value is ready, i.e., NOT a load)
    - MEM/WB (ALU or load result)
- Load-use stall:
    if ID uses a register that EX (ID/EX) will load, stall 1 cycle:
      - freeze PC and IF/ID
      - insert bubble into ID/EX
- Control hazard flush:
    resolve branch/jump in EX; if taken:
      - redirect PC
      - flush IF/ID (wrong-path instruction)
      - ensure next ID/EX is bubble

Supported subset:
R-type: add, sub, and, or, xor, sll, srl, sra, slt, sltu
I-type: addi, andi, ori, xori, slti, sltiu, slli, srli, srai
Mem: lw, sw
Branch: beq, bne, blt, bge, bltu, bgeu
Jump: jal, jalr
"""
import sys 

MASK32 = 0xFFFFFFFF

# nmenonics for supported instruction in order to trace easier 
mnemonics = {
    
    (0x33, 0x0, 0x00): "add", (0x33, 0x0, 0x20): "sub",
    (0x33, 0x1, 0x00): "sll", (0x33, 0x2, 0x00): "slt",
    (0x33, 0x3, 0x00): "sltu", (0x33, 0x4, 0x00): "xor",
    (0x33, 0x5, 0x00): "srl", (0x33, 0x5, 0x20): "sra",
    (0x33, 0x6, 0x00): "or", (0x33, 0x7, 0x00): "and",
    (0x13, 0x0, None): "addi", (0x13, 0x1, None): "slli",
    (0x13, 0x2, None): "slti",(0x13, 0x3, None): "sltiu", 
    (0x13, 0x4, None): "xori", (0x13, 0x5, 0x00): "srli", 
    (0x13, 0x5, 0x20): "srai",(0x13, 0x6, None): "ori", 
    (0x13, 0x7, None): "andi", (0x03, 0x2, None): "lw", 
    (0x23, 0x2, None): "sw", (0x63, 0x0, None): "beq",
    (0x63, 0x1, None): "bne", (0x63, 0x4, None): "blt", 
    (0x63, 0x5, None): "bge", (0x63, 0x6, None): "bltu", 
    (0x63, 0x7, None): "bgeu", (0x37, None, None): "lui", 
    (0x17, None, None): "auipc", (0x6F, None, None): "jal", 
    (0x67, None, None): "jalr",
    
    
}


# ------------------------------------------------------------
# 32-bit helpers
# ------------------------------------------------------------


    #return x as 32-bit unsigned (mask with 0xFFFFFFFF).
def u32(x):
    return x & MASK32


    #interpret x as signed 32-bit two's complement (return Python int).
def s32(x):
    x = x & MASK32
    if x & 0x80000000:
        x = x - 0x100000000
    return x


    #sign-extend 'value' which is 'bits' wide.
    #Example: sign_extend(0b1111, 4) -> -1
def sign_extend(value, bits):
    sign_bit = 1 << (bits - 1)
    if value & sign_bit:
        return value - (1 << bits)
    return value


    #extract bits [hi:lo] inclusive.
def get_bits(x, hi, lo):
    width = hi - lo + 1
    mask = (1 << width) - 1
    return (x >> lo) & mask

# ------------------------------------------------------------
# Immediate generators
# ------------------------------------------------------------

    #: I-type immediate: bits[31:20] sign-extended.
def imm_i(instr):
    return sign_extend(get_bits(instr, 31, 20), 12)

    #: S-type immediate: bits[31:25] + bits[11:7] sign-extended.
def imm_s(instr):
    upper = get_bits(instr, 31, 25)
    lower = get_bits(instr, 11, 7)  
    return sign_extend((upper << 5) | lower, 12)    



    # B-type immediate (branch):
    # imm[12]=instr[31], imm[11]=instr[7], imm[10:5]=instr[30:25], imm[4:1]=instr[11:8], imm[0]=0
    # sign-extend 13 bits
    
def imm_b(instr):

    imm_12 = get_bits(instr, 31, 31)
    imm_11 = get_bits(instr, 7, 7)
    imm_10_5 = get_bits(instr, 30, 25)
    imm_4_1 = get_bits(instr, 11, 8)
    imm_b = (imm_12 << 12) | (imm_11 << 11) | (imm_10_5 << 5) | (imm_4_1 << 1)
    return sign_extend(imm_b, 13)


    # U-type immediate: bits[31:12] << 12.
def imm_u(instr):
    imm_u = get_bits(instr, 31, 12) << 12
    return imm_u


    #: J-type immediate (jal):
    # imm[20]=instr[31], imm[10:1]=instr[30:21], imm[11]=instr[20], imm[19:12]=instr[19:12], imm[0]=0
    # sign-extend 21 bits
    
def imm_j(instr):
    
    imm_20 = get_bits(instr, 31, 31) 
    imm_10_1 = get_bits(instr, 30, 21)
    imm_11 = get_bits(instr, 20, 20)
    imm_19_12 = get_bits(instr, 19, 12)
    imm_j = (imm_20 << 20) | (imm_19_12 << 12) | (imm_11 << 11) | (imm_10_1 << 1)
    return sign_extend(imm_j, 21)


# ------------------------------------------------------------
# Decode + Control
# ------------------------------------------------------------

    #: return dict with fields:
    #  instr, opcode, rd, funct3, rs1, rs2, funct7
    #  imm_I, imm_S, imm_B, imm_U, imm_J
    
def decode(instr):
    d = {}
    d["instr"] = u32(instr)
    d["opcode"] = get_bits(instr, 6, 0)
    d["rd"] = get_bits(instr, 11, 7)
    d["funct3"] = get_bits(instr, 14, 12)
    d["rs1"] = get_bits(instr, 19, 15)
    d["rs2"] = get_bits(instr, 24, 20)
    d["funct7"] = get_bits(instr, 31, 25)

    d["imm_I"] = imm_i(instr)
    d["imm_S"] = imm_s(instr)
    d["imm_B"] = imm_b(instr)
    d["imm_U"] = imm_u(instr)
    d["imm_J"] = imm_j(instr)
    
    return d


    #  Implement control signals as dict.
    #  Required keys:
    #  RegWrite, MemRead, MemWrite, MemToReg, ALUSrc, Branch, Jump, JumpReg,
    #  ALUOp ("R","I","ADDR","BR"), ImmSel ("I","S","B","U","J" or None),
    #  BrType ("beq","bne","blt","bge","bltu","bgeu" or None),
    #  IsNOP (1 if treated as NOP)
    #  Treat instr==0 as NOP.
    
def main_control(d):
    
    c = {
        "RegWrite": 0,
        "MemRead": 0,
        "MemWrite": 0,
        "MemToReg": 0,
        "ALUSrc": 0,
        "Branch": 0,
        "Jump": 0,
        "JumpReg": 0,
        "ALUOp": "ADDR",
        "ImmSel": None,
        "BrType": None,
        "IsNOP": 0,
    }
    
    if d["instr"] == 0:
        c["IsNOP"] = 1
        return c 
    
    
    op = d["opcode"]
    
    if op == 0x33:  # R-type
        c["RegWrite"] = 1
        c["ALUOp"] = "R"
        
    elif op == 0x13:  # I-type
        c["RegWrite"] = 1
        c["ALUOp"] = "I"
        c["ALUSrc"] = 1
        c["ImmSel"] = "I"
        
    elif op == 0x03:  # Load
        c["RegWrite"] = 1
        c["MemRead"] = 1
        c["MemToReg"] = 1 
        c["ALUSrc"] = 1
        c["ImmSel"] = "I"
        
    elif op == 0x23:  # Store
        c["MemWrite"] = 1
        c["ALUSrc"] = 1
        c["ImmSel"] = "S"
    
    elif op == 0x63:  # Branch
        c["Branch"] = 1
        c["ALUOp"] = "B"
        c["ImmSel"] = "B"
        c["BrType"] = d["funct3"]
    
    elif op == 0x37:  # LUI
        c["RegWrite"] = 1
        c["ALUOp"] = "U"
        c["ALUSrc"] = 1
        c["ImmSel"] = "U"
    
    elif op == 0x17:  # AUIPC
        c["RegWrite"] = 1
        c["ALUOp"] = "U"
        c["ALUSrc"] = 1
        c["ImmSel"] = "U"
        
    elif op == 0x6F:  # JAL
        c["RegWrite"] = 1
        c["ALUOp"] = "J"
        c["ALUSrc"] = 1
        c["ImmSel"] = "J"
        c["Jump"] = 1

    elif op == 0x67:  # JALR
        c["RegWrite"] = 1
        c["ALUOp"] = "J"
        c["ALUSrc"] = 1
        c["ImmSel"] = "I"
        c["JumpReg"] = 1
    return c


    # select immediate based on c['ImmSel'] else return 0.
def select_imm(d, c):
    select = c["ImmSel"]
    
    if select == "I":
        return d["imm_I"]
    elif select == "S":
        return d["imm_S"]
    elif select == "B":
        return d["imm_B"]
    elif select == "U":
        return d["imm_U"]
    elif select == "J":
        return d["imm_J"]
    
    return 0


# ------------------------------------------------------------
# ALU control + ALU
# ------------------------------------------------------------

    
    # return ALU op string based on:
    # c['ALUOp']
    # funct3/funct7
    # Output must be one of:
    # ADD SUB AND OR XOR SLL SRL SRA SLT SLTU
    
def alu_control(c, d):
    aluop = c["ALUOp"]
    f3 = d["funct3"]
    f7 = d["funct7"]
    
    if aluop == "ADD":
        return "ADD"
    if aluop == "U":
        return "LUI"
    if aluop =="AUIPC":
        return "AUIPC"
    if aluop == "B":
        return "SUB"
    
    if aluop == "R":
        if f3 == 0x0: return "SUB" if f7 == 0x20 else "ADD"
        if f3 == 0x1: return "SLL"
        if f3 == 0x2: return "SLT"
        if f3 == 0x3: return "SLTU"
        if f3 == 0x4: return "XOR"
        if f3 == 0x5: return "SRL" if f7 == 0x00 else "SRA"
        if f3 == 0x6: return "OR"
        if f3 == 0x7: return "AND"
        
    if aluop == "I":
        if f3 == 0x0: return "ADD"
        if f3 == 0x1: return "SLL"
        if f3 == 0x2: return "SLT"
        if f3 == 0x3: return "SLTU"
        if f3 == 0x4: return "XOR"
        if f3 == 0x5: return "SRL" if f7 == 0x00 else "SRA"
        if f3 == 0x6: return "OR"
        if f3 == 0x7: return "AND"
    

    return "ADD"


    
    #: execute ALU op with 32-bit wraparound.
    # Shift amount = b & 0x1F
    # SLT uses signed compare, SLTU uses unsigned compare.
    # SRA must be arithmetic shift (signed).
    
def alu_exec(alu_op, a, b):
    if alu_op == "ADD": res = (a + b)
    elif alu_op == "SUB": res = (a - b)
    elif alu_op == "AND": res = (a & b)
    elif alu_op == "OR":  res = (a | b)
    elif alu_op == "XOR": res = (a ^ b)
    elif alu_op == "SLL": res = (a << (b & 0x1F))
    elif alu_op == "SRL": res = (a >> (b & 0x1F))
    elif alu_op == "SRA": res = (s32(a) >> (b & 0x1F))
    elif alu_op == "SLT": res = 1 if s32(a) < s32(b) else 0
    elif alu_op == "SLTU": res = 1 if u32(a) < u32(b) else 0
    else: res = 0
    
    return u32(res)


    
    #: implement branch comparisons:
    #  beq:  rs1 == rs2
    #  bne:  rs1 != rs2
    #  blt:  signed(rs1) <  signed(rs2)
    #  bge:  signed(rs1) >= signed(rs2)
    #  bltu: unsigned(rs1) <  unsigned(rs2)
    #  bgeu: unsigned(rs1) >= unsigned(rs2)
    
def branch_taken(br_type, rs1_val, rs2_val):
    
    beq = (br_type == 0x0) and (rs1_val == rs2_val)
    bne = (br_type == 0x1) and (rs1_val != rs2_val)
    
    blt = (br_type == 0x4) and (s32(rs1_val) < s32(rs2_val))
    bge = (br_type == 0x5) and (s32(rs1_val) >= s32(rs2_val))
    bltu = (br_type == 0x6) and (u32(rs1_val) < u32(rs2_val))
    bgeu = (br_type == 0x7) and (u32(rs1_val) >= u32(rs2_val))
    
    if beq or bne or blt or bge or bltu or bgeu:
        return True
    
    return False


# ------------------------------------------------------------
# Data memory (word aligned)
# ------------------------------------------------------------

    
    
    # enforce 4-byte alignment (addr % 4 == 0)
    # return dmem.get(addr, 0) masked to 32-bit

def dmem_load_word(dmem, addr):
    if addr % 4 != 0: 
        raise Exception("Unaligned memory access at address 0x%08X" % addr)
    
    return dmem.get(addr, 0) & MASK32


    

    # enforce 4-byte alignment
    # store 32-bit value into dmem[addr]
    
def dmem_store_word(dmem, addr, value):
    if addr % 4 != 0:
        raise Exception("Unaligned memory access at address 0x%08X" % addr)
    dmem[addr] = value & MASK32
    


# ------------------------------------------------------------
# Pipeline registers
# ------------------------------------------------------------

def make_if_id():
    """IF/ID pipeline register bundle."""
    return {"valid": 0, "pc": 0, "instr": 0}


def make_id_ex():
    """ID/EX pipeline register bundle."""
    return {
        "valid": 0,
        "pc": 0,
        "pc_plus4": 0,
        "d": None,
        "c": None,
        "imm": 0,
        "rs1": 0,
        "rs2": 0,
        "rd": 0,
        "rs1_val": 0,
        "rs2_val": 0,
        "alu_op": "ADD",
    }


def make_ex_mem():
    """EX/MEM pipeline register bundle."""
    return {
        "valid": 0,
        "pc_plus4": 0,
        "c": None,
        "d": None,
        "rd": 0,
        "alu_res": 0,
        "rs2_val_fwd": 0,     # store data after forwarding
        "mem_addr": 0,
        "branch_taken": 0,
        "next_pc": 0,
        "wb_val_for_jumps": 0 # pc+4 for jal/jalr
    }


def make_mem_wb():
    """MEM/WB pipeline register bundle."""
    return {
        "valid": 0,
        "pc_plus4": 0,
        "c": None,
        "d": None,
        "rd": 0,
        "alu_res": 0,
        "mem_data": 0,
        "wb_val_for_jumps": 0
    }


# ------------------------------------------------------------
# Hazard detection helpers
# ------------------------------------------------------------

def uses_rs1(d):
    """
    #: return True if instruction uses rs1.
    Hint: most ops use rs1 except jal (and NOP).
    """
    if d is None or d["instr"] == 0:
        return False
    return d["opcode"] != 0x6F



def uses_rs2(d):
    """
    #: return True if instruction uses rs2.
    Hint: R-type, sw, and branches use rs2.
    """
    if d is None or d["instr"] == 0:
        return False
    return d["opcode"] in [0x33, 0x23, 0x63]  


def is_load_c(c):
    """
    #: return True if control signals represent a load:
      MemRead==1 and MemToReg==1
    """
    return c ["MemRead"] == 1 and c["MemToReg"] == 1


def will_write_c(c):
    """#: return True if RegWrite==1."""
    return c["RegWrite"] == 1


    """
    #: implement forwarding decision for a source register used in EX stage.

    Return (use_forward, value)

    Priority:
      1) EX/MEM if it will write rd and rd matches src_reg AND it is NOT a load.
         Value to forward:
           - if instruction is jal/jalr: forward wb_val_for_jumps (pc+4)
           - else forward alu_res
      2) MEM/WB if it will write rd and rd matches src_reg.
         Value to forward:
           - if jal/jalr: wb_val_for_jumps
           - if load (MemToReg): mem_data
           - else: alu_res

    Note:
      - Never forward to src_reg==0 (x0)
      - EX/MEM forwarding cannot provide load data (not available until MEM/WB)
    """
def forwarding_select(src_reg, ex_mem, mem_wb):
    
    if src_reg == 0:
        return 0, 0
    
    if (ex_mem["valid"] and ex_mem["c"] is not None
            and will_write_c(ex_mem["c"])
            and ex_mem["rd"] == src_reg
            and not is_load_c(ex_mem["c"])):
        if ex_mem["c"]["Jump"] or ex_mem["c"]["JumpReg"]:
            return 1, ex_mem["wb_val_for_jumps"]
        return 1, ex_mem["alu_res"]
        
    if (mem_wb["valid"] and mem_wb["c"] is not None
            and will_write_c(mem_wb["c"])
            and mem_wb["rd"] == src_reg):
        if mem_wb["c"]["Jump"] or mem_wb["c"]["JumpReg"]:
            return 1, mem_wb["wb_val_for_jumps"]
        if is_load_c(mem_wb["c"]):
            return 1, mem_wb["mem_data"]
        return 1, mem_wb["alu_res"]
    
    return 0, 0


    
    # detect classic load-use hazard.

    # If ID/EX is a load writing rd,
    # and IF/ID instruction uses that rd as rs1 or rs2,
    # then return True (need stall).

    # Stall action (in main loop):
    #  - freeze PC and IF/ID (no new fetch)
    #  - insert bubble into ID/EX for 1 cycle
    #  - let EX/MEM and MEM/WB proceed as normal (no need to stall them)
    
# summary of the load-use hazard detection:

    #check if id_ex is valid and has control signals, and if it is a load instruction
    #if not, then there is no hazard and we can return False
    #if id_ex is not valid or has no control signals, return False
    #if id_ex is not a load instruction, return False
    #if if_id is not valid, return False (no instruction to cause hazard)
    #if id_ex is a load instruction, get the destination register (rd)
    #if rd is 0, return False (no hazard since x0 is hardwired to 0)
    #decode the instruction in if_id to get its source registers (rs1 and rs2
    #if if_id instruction uses rs1 and rs1 matches load rd, return True (hazard) 
    
def load_use_hazard(if_id, id_ex):
    if not id_ex["valid"] or id_ex["c"] is None:
        return False
    if not is_load_c(id_ex["c"]):   
        return False

    if not if_id["valid"]:
        return False 
    
    load_rd = id_ex["rd"]
    if load_rd == 0:
        return False 
    
    d = decode(if_id["instr"])
    
    if uses_rs1(d) and d["rs1"] == load_rd:
        return True
    if uses_rs2(d) and d["rs2"] == load_rd:
        return True
    
    return False

# ------------------------------------------------------------
# Trace helpers
# ------------------------------------------------------------

def try_mnemonic(d):
    """
    OPTIONAL but recommended.
    #: return a mnemonic string (add, lw, beq, jal, etc.)
    Return "NOP" for instr==0 or d is None.
    """
    if d is None or d["instr"] == 0:
        return "NOP"
    
    opcode = d["opcode"]
    funct3 = d["funct3"]
    funct7 = d["funct7"]
    
    if (opcode, funct3, funct7) in mnemonics:
        return mnemonics[(opcode, funct3, funct7)]
    if (opcode, funct3, None) in mnemonics:
        return mnemonics[(opcode, funct3, None)]
    if (opcode, None, None) in mnemonics:  
        return mnemonics[(opcode, None, None)]
    return "???"



    
    # return a ONE-LINE string for this cycle trace.

    # Must include at least:
    #  - cycle number
    #  - pc (current or next)
    #  - stall flag
    #  - flush flag
    #  - pipeline contents:
    #      IF/ID, ID/EX, EX/MEM, MEM/WB  (mnemonic recommended)
    #  - optional: WB action (wb_info)

    # Example:
    #  cycle=5 pc=0x00000014 stall=1 flush=0 | IF/ID=add | ID/EX=lw | EX/MEM=NOP | MEM/WB=addi | WB:x5<-0x0000000C
    
def trace_cycle(cycle, pc, stall, flush, if_id, id_ex, ex_mem, mem_wb, wb_info):
    if if_id["valid"]:
        s1 = try_mnemonic(decode(if_id["instr"]))
    else:
        s1 = "NOP"
        
    if id_ex["valid"] and id_ex["d"] is not None:
        s2 = try_mnemonic(id_ex["d"])
    else:
        s2 = "NOP"
        
    if ex_mem["valid"] and ex_mem["d"] is not None:
        s3 = try_mnemonic(ex_mem["d"])
    else:
        s3 = "NOP"
    
    if mem_wb["valid"] and mem_wb["d"] is not None:
        s4 = try_mnemonic(mem_wb["d"])
    else:
        s4 = "NOP"
    
    line = f"cycle={cycle} pc=0x{pc:08X} stall={int(stall)} flush={int(flush)} | IF/ID={s1} | ID/EX={s2} | EX/MEM={s3} | MEM/WB={s4}"
    
    if wb_info:
        line += f" | {wb_info}"
    return line
    


# ------------------------------------------------------------
# Program loader + log writers
# ------------------------------------------------------------

def load_imem_from_file(path):
    """Given."""
    imem = {}
    pc = 0
    f = open(path, "r", encoding="utf-8")
    for line in f:
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            continue
        if s.lower().startswith("0x"):
            s = s[2:]
        instr = int(s, 16) & MASK32
        imem[pc] = instr
        pc += 4
    f.close()
    return imem


def write_trace_log(lines, path):
    f = open(path, "w", encoding="utf-8")
    for ln in lines:
        f.write(ln + "\n")
    f.close()


def write_regs_log(regs, path):
    f = open(path, "w", encoding="utf-8")
    for i in range(32):
        f.write("x%-2d = 0x%08X (%d)\n" % (i, u32(regs[i]), s32(regs[i])))
    f.close()


def write_dmem_log(dmem, path):
    f = open(path, "w", encoding="utf-8")
    for a in sorted(dmem.keys()):
        f.write("0x%08X : 0x%08X (%d)\n" % (u32(a), u32(dmem[a]), s32(dmem[a])))
    f.close()


# ------------------------------------------------------------
# Main pipeline simulation loop
# ------------------------------------------------------------

def main():
    #modified imem load to read from file in the command line argumet (or this case the pipeline tester.py) 
    filename = sys.argv[1] if len(sys.argv) > 1 else "hex_inst.txt"
    imem = load_imem_from_file(filename)
    regs = [0] * 32
    dmem = {}
    pc = 0
    cycle = 0
    max_cycles = 50_000_000
    total_instructions = 0
    load_use_stalls = 0
    control_stalls = 0
    total_stalls = 0
    forwarding_count = 0

    # Pipeline registers (latched at end of each cycle)
    if_id = make_if_id()
    id_ex = make_id_ex()
    ex_mem = make_ex_mem()
    mem_wb = make_mem_wb()

    trace_lines = []
    fetching_done = False

    while cycle < max_cycles:
        # ------------------------------------------------------------
        # WB stage (commit architectural state)
        # ------------------------------------------------------------
        
        # If MEM/WB valid and RegWrite:
        #   - choose wb_val:
        #       if MemToReg: mem_data else alu_res
        #       if Jump and RegWrite: wb_val_for_jumps (pc+4)
        #   - if rd != 0: regs[rd] = wb_val
        #   - enforce regs[0] = 0
        #   - set wb_info string like: "WB: x5<-0x0000000C"
        
        wb_info = ""
    
        if mem_wb["valid"] and mem_wb["c"] is not None and mem_wb["c"]["RegWrite"]:
            rd = mem_wb["rd"]
            
            if mem_wb["c"]["Jump"] or mem_wb["c"]["JumpReg"]:
                wb_val = mem_wb["wb_val_for_jumps"]
            elif mem_wb["c"]["MemToReg"]:
                wb_val = mem_wb["mem_data"]
            else:
                wb_val = mem_wb["alu_res"]
                
            if rd != 0: 
                regs[rd] = wb_val & MASK32
                
            regs[0] = 0
            wb_info = f"WB: x{rd}<-0x{u32(wb_val):08X}"
            
        if mem_wb["valid"] and mem_wb["d"] is not None and mem_wb["d"]["opcode"] != 0:
            total_instructions += 1
            
        # ------------------------------------------------------------
        # MEM stage (data memory access)
        # ------------------------------------------------------------
        
        # If EX/MEM valid:
        #   - pass c,d,rd,alu_res,pc_plus4,wb_val_for_jumps into MEM/WB
        #   - if MemRead and lw (funct3==010): mem_data = dmem_load_word(dmem, addr)
        #   - if MemWrite and sw (funct3==010): dmem_store_word(dmem, addr, rs2_val_fwd)
        #   - store mem_data into MEM/WB
        
        next_mem_wb = make_mem_wb()
        if ex_mem["valid"] and ex_mem["c"] is not None:
            
            next_mem_wb["valid"] = 1
            next_mem_wb["c"] = ex_mem["c"]
            next_mem_wb["d"] = ex_mem["d"]
            next_mem_wb["rd"] = ex_mem["rd"]
            next_mem_wb["alu_res"] = ex_mem["alu_res"]
            next_mem_wb["pc_plus4"] = ex_mem["pc_plus4"]
            next_mem_wb["wb_val_for_jumps"] = ex_mem["wb_val_for_jumps"]
            
            if ex_mem["c"]["MemRead"] and ex_mem["d"]["funct3"] == 0x2:  # lw
                next_mem_wb["mem_data"] = dmem_load_word(dmem, ex_mem["alu_res"])
            elif ex_mem["c"]["MemWrite"] and ex_mem["d"]["funct3"] == 0x2:  # sw
                dmem_store_word(dmem, ex_mem["alu_res"], ex_mem["rs2_val_fwd"])
            

        # ------------------------------------------------------------
        # EX stage (ALU + branch/jump resolution + forwarding)
        # ------------------------------------------------------------

        # If ID/EX valid:
        #   - compute forwarded rs1/rs2 values using forwarding_select(...)
        #   - compute alu_op via id_ex['alu_op'] (precomputed) or call alu_control(c,d)
        #   - select alu_in2 via ALUSrc (imm vs rs2)
        #   - alu_res = alu_exec(...)
        #   - store_data = forwarded rs2 (for sw)
        #
        #   - branch/jump decision resolved in EX:
        #       default next_pc = pc_plus4
        #       if Branch: evaluate branch_taken(BrType, rs1, rs2)
        #           if taken: next_pc = pc + imm_B
        #       if Jump:
        #           taken = True
        #           if JumpReg (jalr): next_pc = (rs1 + imm_I) & ~1
        #           else (jal): next_pc = pc + imm_J
        #
        #   - if taken:
        #       flush = True
        #       redirect_pc = next_pc
        #
        #   - fill EX/MEM bundle with:
        #       c,d,rd,alu_res,mem_addr,rs2_val_fwd,pc_plus4,wb_val_for_jumps
        
        next_ex_mem = make_ex_mem()
        flush = False
        redirect_pc = 0
        if id_ex["valid"] and id_ex["c"] is not None:
            c = id_ex["c"]
            d = id_ex["d"]
            
            fwd1, fwd_val1 = forwarding_select(id_ex["rs1"], ex_mem, mem_wb)
            if fwd1:
                forwarding_count += 1
            rs1_val = fwd_val1 if fwd1 else id_ex["rs1_val"]
            
            fwd2, fwd_val2 = forwarding_select(id_ex["rs2"], ex_mem, mem_wb)
            if fwd2:
                forwarding_count += 1
            rs2_val = fwd_val2 if fwd2 else id_ex["rs2_val"]
            
            imm = id_ex["imm"]
            alu_in2 = imm if c["ALUSrc"] else rs2_val
            alu_op = alu_control(c, d)     
            alu_res = alu_exec(alu_op, rs1_val, alu_in2)
            store_data = rs2_val
            next_pc = id_ex["pc_plus4"]
            
            if c["Branch"]:
                if branch_taken(c["BrType"], rs1_val, rs2_val):
                    next_pc = u32(id_ex["pc"] + imm)
                    flush = True
                    redirect_pc = next_pc
            if c["Jump"]:
                flush = True
                if c["JumpReg"]:
                    next_pc = u32(rs1_val + imm) & ~1
                    redirect_pc = next_pc
                else:
                    next_pc = u32(id_ex["pc"] + imm)
                    redirect_pc = next_pc
                    
            next_ex_mem["valid"] = 1
            next_ex_mem["c"] = c
            next_ex_mem["d"] = d
            next_ex_mem["rd"] = id_ex["rd"]
            next_ex_mem["alu_res"] = alu_res
            next_ex_mem["mem_addr"] = alu_res
            next_ex_mem["rs2_val_fwd"] = store_data
            next_ex_mem["pc_plus4"] = id_ex["pc_plus4"]
            next_ex_mem["wb_val_for_jumps"] = id_ex["pc_plus4"]  # for jal/jalr
            next_ex_mem["branch_taken"] = flush
            next_ex_mem["next_pc"] = next_pc
            
            
            
        # ------------------------------------------------------------
        # ID stage (decode / reg read) + stall insertion
        # ------------------------------------------------------------
        
        # IMPORTANT: This is the stall insertion point. ID stage should detect load-use hazard and set stall to true 
        # if detected. The signal decides if we insert a bubble in ID/EX and freeze IF/ID and PC in the current cycle.
        # If not stall and IF/ID valid:
        #   - decode instruction
        #   - control decode
        #   - imm select
        #   - read regs[rs1], regs[rs2]
        #   - compute alu_op and store in ID/EX
        #
        # If flush:
        #   - override next_id_ex to bubble (valid=0)
        #
        # If stall:
        #   - insert bubble into ID/EX (valid=0)
        
        stall = load_use_hazard(if_id, id_ex)
        if stall:
            load_use_stalls += 1
            total_stalls += 1

        next_id_ex = make_id_ex()
    
        if not stall and if_id["valid"]:
            d = decode(if_id["instr"])
            c = main_control(d)
            imm = select_imm(d, c)
            rs1_val = regs[d["rs1"]]
            rs2_val = regs[d["rs2"]]
            alu_op = alu_control(c, d)
            
            next_id_ex["valid"] = 1
            next_id_ex["pc"] = if_id["pc"]
            next_id_ex["pc_plus4"] = if_id["pc"] + 4
            next_id_ex["d"] = d
            next_id_ex["c"] = c
            next_id_ex["imm"] = imm
            next_id_ex["rs1"] = d["rs1"]
            next_id_ex["rs2"] = d["rs2"]
            next_id_ex["rd"] = d["rd"]
            next_id_ex["rs1_val"] = rs1_val
            next_id_ex["rs2_val"] = rs2_val
            next_id_ex["alu_op"] = alu_op
            
        if flush: 
            next_id_ex = make_id_ex()  # insert bubble on flush
            control_stalls += 1
            total_stalls += 1
            
            
        # ------------------------------------------------------------
        # IF stage (fetch) + PC update + stall/flush handling
        # ------------------------------------------------------------

        # If flush:
        #   - set pc = redirect_pc
        #   - set next_if_id to bubble (flush wrong-path)
        # Else if stall:
        #   - freeze IF/ID and PC (next_if_id = if_id; pc unchanged)
        # Else:
        #   - fetch instr from imem[pc]
        #   - if missing -> fetching_done=True; next_if_id.valid=0
        #   - else fill next_if_id fields (pc,instr,valid=1)
        #   - pc = pc + 4
        
        next_if_id = make_if_id()
        if flush:
            pc = redirect_pc
            next_if_id["valid"] = 0
        elif stall:
            next_if_id = if_id
        else:
            instr = imem.get(pc, None)
            if instr is None:
                fetching_done = True
                next_if_id["valid"] = 0
            else:
                next_if_id["valid"] = 1
                next_if_id["pc"] = pc
                next_if_id["instr"] = instr
                pc += 4
        
        

        # ------------------------------------------------------------
        # Trace line for this cycle (must be readable)
        # ------------------------------------------------------------
        # #:
        trace_lines.append(trace_cycle(cycle, pc, stall, flush, next_if_id, next_id_ex, next_ex_mem, next_mem_wb, wb_info))
    

        # ------------------------------------------------------------
        # Latch pipeline registers (end of cycle)
        # ------------------------------------------------------------
        mem_wb = next_mem_wb
        ex_mem = next_ex_mem
        id_ex = next_id_ex
        if_id = next_if_id

        # ------------------------------------------------------------
        # Halt condition: fetch done + pipeline drained
        # ------------------------------------------------------------
        # #:
        # If fetching_done and all pipeline regs invalid:
        #   break
        if fetching_done and not next_if_id["valid"] and not next_id_ex["valid"] and not next_ex_mem["valid"] and not next_mem_wb["valid"]:
            break

        cycle += 1

    total_cycles = cycle + 1
    cpi = total_cycles / total_instructions if total_instructions > 0 else 0
    
    
    # Write logs
    write_trace_log(trace_lines, "trace.log")
    write_regs_log(regs, "regs_final.log")
    write_dmem_log(dmem, "dmem_final.log")

    print("HALT")
    print("cycles =", cycle)
    print("total instructions =", total_instructions)
    print("load use stalls =", load_use_stalls)
    print("control stalls =", control_stalls)
    print("total stalls =", total_stalls)
    print("forwarding count =", forwarding_count)  
    print("pipeline_cpi =", round(cpi, 5))
    print("wrote trace.log, regs_final.log, dmem_final.log")


if __name__ == "__main__":
    main()
