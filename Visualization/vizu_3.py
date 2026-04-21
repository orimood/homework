import streamlit as st
import pandas as pd
import plotly.express as px

# Load the dataset
data_path = "train_delay_good.csv"
df = pd.read_csv(data_path)

# Streamlit title and instructions
st.title("Interactive Pie Chart")
st.write("Use the filters below to interact with the pie chart.")

# Filter for Year
year_options = df['shana'].unique()
selected_year = st.selectbox("Select Year", options=year_options)

# Filter for Month
month_options = df['hodesh'].unique()
selected_month = st.selectbox("Select Month", options=month_options)

# Filter for Status
status_options = df['station_status_nm'].unique()
selected_status = st.selectbox("Select Status", options=status_options)

# Filter the dataset based on year and month selections
filtered_df = df[
    (df['shana'] == selected_year) &
    (df['hodesh'] == selected_month)
]

# Calculate percentages for each train station (city)
if not filtered_df.empty:
    # Filter further based on the selected status
    status_df = filtered_df[filtered_df['station_status_nm'] == selected_status]

    # Calculate total status count per city
    total_counts_per_city = (
        filtered_df.groupby('train_station_nm')['status_count'].sum().reset_index()
    )
    total_counts_per_city.columns = ['train_station_nm', 'total_status_count']

    # Merge total counts with status_df to calculate percentages
    status_df = status_df.merge(total_counts_per_city, on='train_station_nm')
    status_df['percentage'] = (
        status_df['status_count'] / status_df['total_status_count']
    ) * 100

    # Add a multiselect box for cities
    city_options = status_df['train_station_nm'].unique()
    selected_cities = st.multiselect(
        "Select Cities to Display", options=city_options, default=city_options
    )

    # Filter status_df based on selected cities
    filtered_status_df = status_df[status_df['train_station_nm'].isin(selected_cities)]

    # Create the pie chart
    if not filtered_status_df.empty:
        fig = px.pie(
            filtered_status_df,
            names='train_station_nm',  # Show train stations as categories
            values='percentage',       # Use the calculated percentages
            title=f"Percentage of '{selected_status}' by Train Station",
            hole=0.3  # Optional: Makes it a donut chart for better readability
        )
        # Update the chart to show percentages inside
        fig.update_traces(textinfo='percent+label', textfont_size=14)
        st.plotly_chart(fig)
    else:
        st.write("No data available for the selected cities.")
else:
    st.write("No data available for the selected filters.")
