from eppy.modeleditor import IDF

# Tell eppy where EnergyPlus's IDD/schema file is
idd_path = r"C:\EnergyPlusV26-1-0\Energy+.idd"

# Our project files
idf_path = r"models\baseline.idf"
epw_path = r"weather\weather.epw"

print("Loading EnergyPlus model...")

IDF.setiddname(idd_path)

idf = IDF(idf_path, epw_path)

print("Model loaded successfully!")
print()
print("Zones found in the building:")

for zone in idf.idfobjects["ZONE"]:
    print(" -", zone.Name)