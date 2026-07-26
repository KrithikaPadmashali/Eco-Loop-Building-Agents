from eppy.modeleditor import IDF

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"
IDF_PATH = r"models\baseline.idf"
EPW_PATH = r"weather\weather.epw"

IDF.setiddname(IDD_PATH)
idf = IDF(IDF_PATH, EPW_PATH)

print("\n========== DUAL SETPOINTS ==========\n")

setpoints = idf.idfobjects["THERMOSTATSETPOINT:DUALSETPOINT"]

print("Number of Dual Setpoints:", len(setpoints))
print()

for sp in setpoints:
    print("Dual Setpoint Name:")
    print(sp.Name)

    print("Heating Schedule:")
    print(sp.Heating_Setpoint_Temperature_Schedule_Name)

    print("Cooling Schedule:")
    print(sp.Cooling_Setpoint_Temperature_Schedule_Name)

    print("--------------------------------")