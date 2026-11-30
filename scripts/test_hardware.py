from app import hardware

print (hardware.detect())
for m in hardware.catalog_with_fit():
    print(f'{m["name"]:26} {m["fit"]}')