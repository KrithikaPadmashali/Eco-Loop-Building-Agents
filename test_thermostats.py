from eppy.modeleditor import IDF

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"
IDF_PATH = r"models\baseline.idf"
EPW_PATH = r"weather\weather.epw"

IDF.setiddname(IDD_PATH)

idf = IDF(IDF_PATH, EPW_PATH)

print("\n========== THERMOSTATS ==========\n")

thermostats = idf.idfobjects["ZONECONTROL:THERMOSTAT"]

print("Number of thermostats:", len(thermostats))
print()

for thermostat in thermostats:
    print("Thermostat Name:")
    print(thermostat.Name)

    print("Zone:")
    print(thermostat.Zone_or_ZoneList_Name)

    print("Control Type Schedule:")
    print(thermostat.Control_Type_Schedule_Name)

    print("Control 1 Object Type:")
    print(thermostat.Control_1_Object_Type)

    print("Control 1 Name:")
    print(thermostat.Control_1_Name)

    print("--------------------------------")