import streamlit as st
from google.cloud import bigquery
import requests

st.set_page_config(page_title="Movie Analytics App", layout="centered")
st.title("Movie Analytics App")

client = bigquery.Client(project="cloud-analytics-489523")

# =============================
# TMDB CONFIG
# =============================
TMDB_API_KEY = "94cfb626ee1e4ba0f457de2175068039"
TMDB_SEARCH_URL = "https://api.themoviedb.org/3/search/movie"
TMDB_MOVIE_DETAILS_URL = "https://api.themoviedb.org/3/movie"
TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

# =============================
# LOAD OPTIONS
# =============================
@st.cache_data
def load_titles():
    query = """
    SELECT DISTINCT title
    FROM `cloud-analytics-489523.movies_db.movies`
    ORDER BY title
    """
    df = client.query(query).to_dataframe()
    return [""] + df["title"].tolist()

@st.cache_data
def load_languages():
    query = """
    SELECT DISTINCT language
    FROM `cloud-analytics-489523.movies_db.movies`
    WHERE language IS NOT NULL AND language != ''
    ORDER BY language
    """
    df = client.query(query).to_dataframe()
    return ["All"] + df["language"].tolist()

@st.cache_data
def load_genres():
    query = """
    SELECT DISTINCT genres
    FROM `cloud-analytics-489523.movies_db.movies`
    WHERE genres IS NOT NULL AND genres != ''
    """
    df = client.query(query).to_dataframe()

    genre_set = set()

    for value in df["genres"].dropna():
        for g in str(value).split("|"):
            g = g.strip()
            if g:
                genre_set.add(g)

    return ["All"] + sorted(list(genre_set))

# =============================
# TMDB FUNCTIONS
# =============================
def get_tmdb_movie_data(title: str, year=None):

    clean_title = title.split("(")[0].strip()

    params = {
        "api_key": TMDB_API_KEY,
        "query": clean_title,
        "include_adult": "false",
    }

    if year:
        params["year"] = year

    search_resp = requests.get(TMDB_SEARCH_URL, params=params, timeout=20)
    search_resp.raise_for_status()
    search_data = search_resp.json()

    results = search_data.get("results", [])

    if not results:
        return None

    movie_id = results[0]["id"]

    details_url = f"{TMDB_MOVIE_DETAILS_URL}/{movie_id}"

    details_params = {
        "api_key": TMDB_API_KEY,
        "append_to_response": "credits"
    }

    details_resp = requests.get(details_url, params=details_params, timeout=20)
    details_resp.raise_for_status()

    return details_resp.json()

# =============================
# DISPLAY TMDB DETAILS
# =============================
def show_tmdb_details(title: str, year=None):

    try:
        tmdb = get_tmdb_movie_data(title, year)

        if not tmdb:
            st.info("No TMDB details found for this movie.")
            return

        st.subheader("Enriched movie details")

        poster_path = tmdb.get("poster_path")
        overview = tmdb.get("overview")
        release_date = tmdb.get("release_date")
        vote_average = tmdb.get("vote_average")

        credits = tmdb.get("credits", {})

        cast_list = []

        for person in credits.get("cast", [])[:5]:
            cast_list.append(person.get("name"))

        col1, col2 = st.columns([1,2])

        with col1:
            if poster_path:
                poster_url = f"{TMDB_IMAGE_BASE_URL}{poster_path}"
                st.image(poster_url, use_container_width=True)
            else:
                st.write("No poster available.")

        with col2:

            if overview:
                st.write("**Overview:**", overview)

            if release_date:
                st.write("**Release date:**", release_date)

            if vote_average is not None:
                st.write("**TMDB rating:**", vote_average)

            if cast_list:
                st.write("**Cast:**", ", ".join(cast_list))

        st.caption(
            "This product uses the TMDB API but is not endorsed or certified by TMDB."
        )

    except Exception as e:
        st.warning(f"TMDB details could not be loaded: {e}")

# =============================
# LOAD DATA
# =============================
all_titles = load_titles()
all_languages = load_languages()
all_genres = load_genres()

# =============================
# SEARCH BY TITLE
# =============================
st.subheader("Search movie")

selected_title = st.selectbox(
    "Start typing a movie title",
    all_titles
)

if selected_title:

    query_movie = f"""
    SELECT
        title,
        genres,
        language,
        release_year
    FROM `cloud-analytics-489523.movies_db.movies`
    WHERE title = "{selected_title}"
    LIMIT 1
    """

    movie_df = client.query(query_movie).to_dataframe()

    if not movie_df.empty:

        st.subheader("Movie details")

        st.write("Title:", movie_df["title"].iloc[0])
        st.write("Genres:", movie_df["genres"].iloc[0])
        st.write("Language:", movie_df["language"].iloc[0])
        st.write("Release year:", movie_df["release_year"].iloc[0])

        show_tmdb_details(
            title=movie_df["title"].iloc[0],
            year=int(movie_df["release_year"].iloc[0])
        )

st.divider()

# =============================
# FILTERS
# =============================
st.subheader("Or search with filters")

genre = st.selectbox("Genre", all_genres)
language = st.selectbox("Language", all_languages)

year = st.number_input(
    "Released after year",
    min_value=1900,
    max_value=2025,
    value=2000
)

rating = st.slider(
    "Minimum rating",
    0.0,
    5.0,
    4.0
)

# =============================
# FILTER SEARCH
# =============================
if st.button("Search by filters"):

    genre_condition = "TRUE"
    language_condition = "TRUE"

    if genre != "All":
        genre_condition = f"m.genres LIKE '%{genre}%'"

    if language != "All":
        language_condition = f"m.language = '{language}'"

    query_filters = f"""
    SELECT
        m.title,
        m.genres,
        m.language,
        m.release_year,
        AVG(r.rating) AS avg_rating
    FROM `cloud-analytics-489523.movies_db.movies` m
    JOIN `cloud-analytics-489523.movies_db.ratings` r
    ON m.movieId = r.movieId
    WHERE
        m.release_year >= {year}
        AND {genre_condition}
        AND {language_condition}
    GROUP BY
        m.title,
        m.genres,
        m.language,
        m.release_year
    HAVING avg_rating >= {rating}
    ORDER BY avg_rating DESC
    """

    df = client.query(query_filters).to_dataframe()
    st.session_state["results_df"] = df

if "results_df" in st.session_state:

    df = st.session_state["results_df"]

    st.subheader("Filtered results")

    event = st.dataframe(
        df,
        use_container_width=True,
        on_select="rerun",
        selection_mode="single-row"
    )

    if event.selection.rows:

        selected_index = event.selection.rows[0]
        selected_row = df.iloc[selected_index]

        st.subheader("Movie details")

        st.write("Title:", selected_row["title"])
        st.write("Genres:", selected_row["genres"])
        st.write("Language:", selected_row["language"])
        st.write("Release year:", selected_row["release_year"])
        st.write("Average rating:", round(selected_row["avg_rating"], 2))

        show_tmdb_details(
            title=selected_row["title"],
            year=int(selected_row["release_year"])
        )
