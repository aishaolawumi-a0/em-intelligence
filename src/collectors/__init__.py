"""
Data collectors. Each module talks to one external source and returns a tidy
pandas DataFrame. Collectors only fetch and reshape data; checking it is the
job of src/cleaning.py and saving it is the job of src/pipeline.py.
"""
