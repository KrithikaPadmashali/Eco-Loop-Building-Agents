from eppy.modeleditor import IDF

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"

INPUT_IDF = r"models\baseline_7day.idf"
OUTPUT_IDF = r"models\baseline_7day_outputs.idf"

EPW_PATH = r"weather\weather.epw"

IDF.setiddname(IDD_PATH)

print("Loading 7-day baseline model...")

idf = IDF(INPUT_IDF, EPW_PATH)


# --------------------------------------------------
# Function for requesting an EnergyPlus output
# --------------------------------------------------

def add_output_variable(variable_name, frequency="Hourly"):

    idf.newidfobject(
        "OUTPUT:VARIABLE",
        Key_Value="*",
        Variable_Name=variable_name,
        Reporting_Frequency=frequency,
    )

    print("Added:", variable_name)


print("\nAdding output variables...\n")


# --------------------------------------------------
# 1. Actual zone temperature
# --------------------------------------------------

add_output_variable(
    "Zone Mean Air Temperature"
)


# --------------------------------------------------
# 2. Heating thermostat setpoint
# --------------------------------------------------

add_output_variable(
    "Zone Thermostat Heating Setpoint Temperature"
)


# --------------------------------------------------
# 3. Cooling thermostat setpoint
# --------------------------------------------------

add_output_variable(
    "Zone Thermostat Cooling Setpoint Temperature"
)


# --------------------------------------------------
# 4. Thermal comfort - PMV
# --------------------------------------------------

add_output_variable(
    "Zone Thermal Comfort Fanger Model PMV"
)


# --------------------------------------------------
# 5. Facility electricity
# --------------------------------------------------

idf.newidfobject(
    "OUTPUT:METER",
    Key_Name="Electricity:Facility",
    Reporting_Frequency="Hourly",
)

print("Added: Electricity:Facility meter")


# --------------------------------------------------
# Save NEW model
# --------------------------------------------------

idf.saveas(OUTPUT_IDF)

print("\nSUCCESS!")
print("Created:")
print(OUTPUT_IDF)