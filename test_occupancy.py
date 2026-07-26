from eppy.modeleditor import IDF

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"
IDF_PATH = r"models\baseline_7day_outputs.idf"
EPW_PATH = r"weather\weather.epw"

try:
    IDF.setiddname(IDD_PATH)
except IDF.IDDAlreadySetError:
    pass

idf = IDF(IDF_PATH, EPW_PATH)

print("\n========== PEOPLE OBJECTS ==========\n")

for person in idf.idfobjects["PEOPLE"]:

    print("Name:", person.Name)

    print(
        "Zone:",
        person.Zone_or_ZoneList_or_Space_or_SpaceList_Name
    )

    print(
        "Occupancy Schedule:",
        person.Number_of_People_Schedule_Name
    )

    print("--------------------------------")
print("\n========== OCCUPANCY SCHEDULE ==========\n")

schedule_name = "BLDG_OCC_SCH"

found = False

for schedule_type in [
    "SCHEDULE:COMPACT",
    "SCHEDULE:CONSTANT",
]:

    for schedule in idf.idfobjects[schedule_type]:

        if schedule.Name.upper() == schedule_name.upper():

            print("FOUND!")
            print("Schedule type:", schedule_type)
            print()
            print(schedule)

            found = True


if not found:
    print(
        f"{schedule_name} was not found "
        "as Schedule:Compact or Schedule:Constant."
    )