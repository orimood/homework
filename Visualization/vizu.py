import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

# Load the dataset
file_path = r"train_delay_good.csv"
data = pd.read_csv(file_path)

# Filter data for trips starting at "Sderot" and from 2019 onwards
filtered_data = data[
    (data['train_station_nm'] == 'שדרות') &
    (data['shana'] >= 2019) &
    (data['shana'] < 2025)  # Exclude 2025 and later
].copy()

# Calculate the total trips per month
trips_per_month = filtered_data.groupby(['shana', 'hodesh'])['status_count'].sum().reset_index()

# Combine year and month for plotting
trips_per_month['year_month'] = trips_per_month['shana'].astype(str) + '-' + trips_per_month['hodesh'].astype(str).str.zfill(2)
trips_per_month = trips_per_month.sort_values(by=['shana', 'hodesh']).reset_index(drop=True)

# Sidebar Filters for Interactivity
st.sidebar.title("Filters and Annotations")
selected_year = st.sidebar.selectbox("Select Year", ["All"] + sorted(filtered_data['shana'].unique().tolist()))
annotations = st.sidebar.multiselect(
    "Select Annotations",
    options=["Corona (2020-03)", "War (2023-10)", "Repair Work (2024-11)"],
    default=["Corona (2020-03)", "War (2023-10)", "Repair Work (2024-11)"]
)

# Define annotation mapping
annotation_mapping = {
    "Corona (2020-03)": {"date": "2020-03", "text": "Corona", "color": "red", "offset": (-30, -40)},
    "War (2023-10)": {"date": "2023-10", "text": "War", "color": "orange", "offset": (-30, 20)},
    "Repair Work (2024-11)": {"date": "2024-11", "text": "Repair Work", "color": "green", "offset": (0, 40)}
}

# Filter by year if selected
if selected_year != "All":
    trips_per_month = trips_per_month[trips_per_month['shana'] == int(selected_year)].reset_index(drop=True)

# Plot the trips per month
fig, ax = plt.subplots(figsize=(14, 7))
fig.patch.set_facecolor('#2E2E2E')  # Dark gray background for the figure
ax.set_facecolor('#1E1E1E')         # Slightly darker shade for the plot area

# Plot line chart
ax.plot(
    trips_per_month['year_month'],
    trips_per_month['status_count'],
    marker='o',
    linestyle='-',
    linewidth=2,
    color='#00BFFF',  # Cyan color for the line
    markerfacecolor='yellow',
)

# Add annotations if selected
for annotation in annotations:
    if annotation in annotation_mapping:
        ann = annotation_mapping[annotation]
        date = ann["date"]
        if date in trips_per_month['year_month'].values:
            x_idx = trips_per_month[trips_per_month['year_month'] == date].index[0]  # Correct index after filtering
            y_value = trips_per_month.loc[x_idx, 'status_count']
            ax.annotate(
                ann["text"],
                (x_idx, y_value),
                textcoords="offset points",
                xytext=ann["offset"],
                ha='center',
                fontsize=14,
                fontweight='bold',
                color=ann["color"]
            )
            ax.scatter(
                x_idx, y_value, color=ann["color"], s=100, zorder=5  # Highlight the point
            )

# Add labels, title, and grid
ax.set_title('Monthly Trips from Sderot (Starting 2019)', fontsize=20, fontweight='bold', color='white')
ax.set_xlabel('Year-Month', fontsize=16, color='white')
ax.set_ylabel('Number of Trips', fontsize=16, color='#B0B0B0')  # Light gray for y-axis label
ax.tick_params(axis='y', labelcolor='#6699CC')  # Muted blue for y-axis ticks
ax.grid(color='gray', linestyle='--', linewidth=0.5, alpha=0.5)


# Customize x-axis ticks to show fewer labels
x_labels = trips_per_month['year_month'].unique()
reduced_labels = [x_labels[i] if i % 6 == 0 else '' for i in range(len(x_labels))]  # Show labels every 6 months
ax.set_xticks(range(len(x_labels)))
ax.set_xticklabels(
    reduced_labels,
    rotation=45,
    fontsize=12,
    color='white'
)

# Legend placement with larger font size
ax.legend(fontsize=14, loc='upper left', frameon=False)

# Adjust layout
plt.tight_layout()

# Display the plot in Streamlit
st.pyplot(fig)