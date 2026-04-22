"""
Rewrites basic.rou.xml so that only 1 in every 50 vehicles is an ambulance.
(Previously every 10th vehicle was emergency = ~10%, unrealistically high)
New rate: every 50th vehicle = ~2%, so 1 ambulance every ~2.5 minutes of sim time.
"""
import re

INPUT  = r"sim\basic.rou.xml"
OUTPUT = r"sim\basic.rou.xml"

AMBULANCE_EVERY = 20   # Change this number to adjust frequency

with open(INPUT, "r", encoding="utf-8") as f:
    content = f.read()

# Find all vehicle opening tags and fix their type
def fix_vehicle_type(m):
    tag   = m.group(0)
    vid   = int(m.group(1))
    # Only vehicles whose id is a multiple of AMBULANCE_EVERY get emergency type
    if vid % AMBULANCE_EVERY == 0:
        # Ensure type="emergency" is present
        if 'type=' in tag:
            tag = re.sub(r'type="[^"]*"', 'type="emergency"', tag)
        else:
            tag = tag.replace('<vehicle ', '<vehicle type="emergency" ')
    else:
        # Remove emergency type if present
        tag = re.sub(r'\s*type="emergency"', '', tag)
    return tag

new_content = re.sub(
    r'<vehicle\s[^>]*?id="(\d+)"[^>]*>',
    fix_vehicle_type,
    content
)

with open(OUTPUT, "w", encoding="utf-8") as f:
    f.write(new_content)

# Count how many of each type
total    = len(re.findall(r'<vehicle\s', new_content))
emg      = len(re.findall(r'type="emergency"', new_content))
civilian = total - emg

print(f"[OK] Route file updated.")
print(f"   Total vehicles : {total}")
print(f"   Ambulances     : {emg}  ({emg/total*100:.1f}%)")
print(f"   Civilian cars  : {civilian}  ({civilian/total*100:.1f}%)")
print(f"   Ambulance every: ~{AMBULANCE_EVERY * 3:.0f}s of simulation time")
