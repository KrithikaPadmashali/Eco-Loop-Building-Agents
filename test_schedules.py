from eppy.modeleditor import IDF

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"
IDF_PATH = r"models\baseline.idf"
EPW_PATH = r"weather\weather.epw"

IDF.setiddname(IDD_PATH)
idf = IDF(IDF_PATH, EPW_PATH)

TARGETS = ["HTGSETP_SCH", "CLGSETP_SCH"]

print("\n========== SEARCHING FOR SETPOINT SCHEDULES ==========\n")

schedule_types = [
    "SCHEDULE:CONSTANT",
    "SCHEDULE:COMPACT",
    "SCHEDULE:YEAR",
    "SCHEDULE:FILE",
]

for target in TARGETS:

    print(f"\nLooking for: {target}")
    print("=" * 50)

    found = False

    for schedule_type in schedule_types:

        for schedule in idf.idfobjects[schedule_type]:

            if schedule.Name.upper() == target.upper():

                found = True

                print("FOUND!")
                print("Schedule type:", schedule_type)
                print()
                print(schedule)

    if not found:
        print("Schedule not found in the common schedule types.")