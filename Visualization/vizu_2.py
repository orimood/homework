import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

# Load the dataset
file_path = "train_delay_good.csv"
data = pd.read_csv(file_path)

# Sidebar for user interaction
st.sidebar.title("Interactive Filters")
selected_year = st.sidebar.selectbox("Filter by Year", ["All"] + sorted([year for year in data['shana'].unique() if 2019 <= year < 2025]))
annotations = st.sidebar.multiselect(
    "Annotations to Highlight",
    options=["Corona (2020-03)", "War (2023-10)", "Repair (2024-11)"],
    default=["Corona (2020-03)", "War (2023-10)", "Repair (2024-11)"]
)

# Filter data for trips starting at "Sderot" and from 2019 to 2024
filtered_data = data[
    (data['train_station_nm'] == 'שדרות') &
    (data['shana'] >= 2019) &
    (data['shana'] < 2025)  # Exclude 2025 and later
].copy()

# Filter by year if a specific year is selected
if selected_year != "All":
    filtered_data = filtered_data[filtered_data['shana'] == int(selected_year)]

# Calculate the total trips per month
trips_per_month = filtered_data.groupby(['shana', 'hodesh'])['status_count'].sum().reset_index()

# Combine year and month for plotting
trips_per_month['year_month'] = trips_per_month['shana'].astype(str) + '-' + trips_per_month['hodesh'].astype(str).str.zfill(2)
trips_per_month = trips_per_month.sort_values(by=['shana', 'hodesh']).reset_index(drop=True)

# Annotation mapping
annotation_mapping = {
    "Corona (2020-03)": {"date": "2020-03", "text": "Corona"},
    "War (2023-10)": {"date": "2023-10", "text": "War"},
    "Repair (2024-11)": {"date": "2024-11", "text": "Repair"}
}

# Plotting
fig, ax = plt.subplots(figsize=(14, 7))

# Set dark theme
fig.patch.set_facecolor('#2E2E2E')  # Dark figure background
ax.set_facecolor('#1E1E1E')         # Darker plot background

# Plot bar chart
ax.bar(
    trips_per_month['year_month'],
    trips_per_month['status_count'],
    color='skyblue',
    alpha=0.8,
    label='Trips from Sderot'
)

# Add annotations dynamically
for annotation in annotations:
    if annotation in annotation_mapping:
        ann = annotation_mapping[annotation]
        date = ann["date"]
        if date in trips_per_month['year_month'].values:
            x_idx = trips_per_month[trips_per_month['year_month'] == date].index[0]
            y_value = trips_per_month.loc[x_idx, 'status_count']
            ax.annotate(
                ann["text"],
                (x_idx, y_value),
                textcoords="offset points",
                xytext=(0, 20),  # Offset annotation slightly above the bar
                ha='center',
                fontsize=14,
                fontweight='bold',
                color='red'
            )
            # Highlight the annotated bar
            ax.bar(
                x_idx,
                y_value,
                color='red',
                alpha=0.8
            )

# Add title, labels, and grid
ax.set_title('Monthly Trips from Sderot (Starting 2019)', fontsize=20, fontweight='bold', color='white')
ax.set_xlabel('Year-Month', fontsize=14, color='white')
ax.set_ylabel('Number of Trips', fontsize=14, color='white')
ax.grid(color='gray', linestyle='--', linewidth=0.5, alpha=0.5)

# Customize y-axis labels color
ax.tick_params(axis='y', colors='white')  # <-- This line changes the Y-axis ticks color to white


# Customize x-axis labels
x_labels = trips_per_month['year_month'].unique()
reduced_labels = [x_labels[i] if i % 3 == 0 else '' for i in range(len(x_labels))]
ax.set_xticks(range(len(x_labels)))
ax.set_xticklabels(
    reduced_labels,
    rotation=45,
    fontsize=10,
    color='white'
)

# Legend
ax.legend(fontsize=12, loc='upper left', frameon=False)

# Adjust layout
plt.tight_layout()

# Display the plot in Streamlit
st.pyplot(fig)