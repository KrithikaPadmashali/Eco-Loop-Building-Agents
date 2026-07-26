from eppy.modeleditor import IDF

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"

INPUT_IDF = r"models\baseline_7day_outputs.idf"
OUTPUT_IDF = r"models\controlled_25C.idf"

EPW_PATH = r"weather\weather.epw"

IDF.setiddname(IDD_PATH)

print("Loading baseline model...")

idf = IDF(INPUT_IDF, EPW_PATH)


# --------------------------------------------------
# Find the cooling schedule
# --------------------------------------------------

cooling_schedule = None

for schedule in idf.idfobjects["SCHEDULE:COMPACT"]:

    if schedule.Name.upper() == "CLGSETP_SCH":
        cooling_schedule = schedule
        break


if cooling_schedule is None:
    raise RuntimeError("CLGSETP_SCH was not found!")


print("\nFound cooling schedule:")
print(cooling_schedule)


# --------------------------------------------------
# Change occupied cooling setpoints
#
# Existing schedule:
#
# Weekdays:
# 06:00 - 22:00 = 24°C
#
# Saturday:
# 06:00 - 18:00 = 24°C
#
# We change ONLY those 24°C values to 25°C.
#
# Unoccupied 26.7°C values remain unchanged.
# --------------------------------------------------

changes = 0

for i in range(1, 19):

    field_name = f"Field_{i}"

    try:
        value = getattr(cooling_schedule, field_name)
    except AttributeError:
        continue

    try:
        numeric_value = float(value)

        if numeric_value == 24.0:

            print(
                f"Changing {field_name}: "
                f"{numeric_value}°C -> 25.0°C"
            )

            setattr(
                cooling_schedule,
                field_name,
                25.0
            )

            changes += 1

    except (ValueError, TypeError):
        pass


print()
print("Number of setpoint values changed:", changes)


if changes == 0:
    raise RuntimeError(
        "No 24°C cooling setpoints were found."
    )


# --------------------------------------------------
# Save as a NEW model
# --------------------------------------------------

idf.saveas(OUTPUT_IDF)

print()
print("SUCCESS!")
print("Controlled model created:")
print(OUTPUT_IDF)