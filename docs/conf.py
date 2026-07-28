"""
Sphinx Configuration for FinSight AI Documentation
==================================================

This configuration file builds comprehensive documentation for the FinSight AI trading system
including API documentation, tutorials, examples, and architecture overviews.
"""

import os
import sys

sys.path.insert(0, os.path.abspath('..'))

# Project information
project = 'FinSight AI Trading System'
copyright = '2025, FinSight AI Team'
author = 'FinSight AI Team'
version = '2.0.0'
release = '2.0.0'

# General configuration
extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.autosummary',
    'sphinx.ext.doctest',
    'sphinx.ext.intersphinx',
    'sphinx.ext.todo',
    'sphinx.ext.coverage',
    'sphinx.ext.mathjax',
    'sphinx.ext.ifconfig',
    'sphinx.ext.viewcode',
    'sphinx.ext.githubpages',
    'sphinx_rtd_theme',
    'sphinx.ext.napoleon',  # For Google/NumPy style docstrings
]

# AutoDoc settings
autodoc_default_options = {
    'members': True,
    'member-order': 'bysource',
    'special-members': '__init__',
    'undoc-members': True,
    'exclude-members': '__weakref__'
}

# Napoleon settings (Google/NumPy style docstrings)
napoleon_google_docstring = True
napoleon_numpy_docstring = True
napoleon_include_init_with_doc = True
napoleon_include_private_with_doc = False
napoleon_include_special_with_doc = True
napoleon_use_admonition_for_examples = False
napoleon_use_admonition_for_notes = False
napoleon_use_admonition_for_references = False
napoleon_use_ivar = False
napoleon_use_param = True
napoleon_use_rtype = True

# AutoSummary settings
autosummary_generate = True
autosummary_imported_members = True

# Intersphinx mapping
intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'numpy': ('https://numpy.org/doc/stable/', None),
    'pandas': ('https://pandas.pydata.org/docs/', None),
    'torch': ('https://pytorch.org/docs/stable/', None),
    'sklearn': ('https://scikit-learn.org/stable/', None),
    'matplotlib': ('https://matplotlib.org/stable/', None),
    'plotly': ('https://plotly.com/python-api-reference/', None),
}

# Templates path
templates_path = ['_templates']

# Source file suffixes
source_suffix = {
    '.rst': None,
    '.md': None,
}

# Master document
master_doc = 'index'

# Language
language = 'en'

# Timezone
timezone = 'UTC'

# Options for HTML output
html_theme = 'sphinx_rtd_theme'
html_theme_options = {
    'navigation_depth': 4,
    'collapse_navigation': False,
    'sticky_navigation': True,
    'includehidden': True,
    'titles_only': False
}

# Theme path
html_theme_path = ['_themes']

# Add any paths that contain custom static files (such as style sheets) here
html_static_path = ['_static']

# Custom sidebar templates
html_sidebars = {
    '**': [
        'about.html',
        'navigation.html',
        'relations.html',
        'searchbox.html',
        'donate.html',
    ]
}

# HTML title
html_title = f"{project} {version} Documentation"

# HTML short title
html_short_title = f"{project} {version}"

# Logo
html_logo = '_static/logo.png'

# Favicon
html_favicon = '_static/favicon.ico'

# HTML show source link
html_show_sourcelink = True

# HTML show sitemap
html_show_sitemap = True

# HTML split index
html_split_index = False

# HTML context
html_context = {
    'display_github': False,
    'github_user': 'finsight-ai',
    'github_repo': 'trading-system',
    'github_version': 'main',
}

# Python domain settings
python_domain_options = {
    'type_to_cli': True,
    'type_to_xref': True,
}

# LaTeX options
latex_elements = {
    'papersize': 'letterpaper',
    'pointsize': '10pt',
    'preamble': '',
    'figure_align': 'htbp',
    'classoptions': ',openany',
}

# LaTeX document
latex_documents = [
    (master_doc, 'FinSightAI.tex', 
     'FinSight AI Trading System Documentation',
     'FinSight AI Team', 'manual'),
]

# Man pages
man_pages = [
    (master_doc, 'finsightai', 
     'FinSight AI Trading System [VERSION]', 
     [author], 1)
]

# Texinfo
texinfo_documents = [
    (master_doc, 'FinSightAI', 
     'FinSight AI Trading System Documentation',
     author, 'FinSight AI Team', 
     'A comprehensive AI-powered trading system.', 
     'Miscellaneous'),
]

# Extension configuration
# -- Options for intersphinx extension ---------------------------------------
intersphinx_timeout = 10

# -- Options for todo extension ----------------------------------------------
todo_include_todos = True
todo_emit_warnings = True

# -- Options for coverage extension ------------------------------------------
coverage_show_missing_items = True

# -- Custom configuration ----------------------------------------------------

# Add any paths that contain custom templates here
html_context['css_files'] = [
    '_static/css/custom.css',
]

# Additional CSS files
def setup(app):
    app.add_css_file('css/custom.css')

# API reference configuration
api_doc_config = {
    'members': True,
    'undoc-members': True,
    'show-inheritance': True,
    'inherited-members': True,
}

# Markdown support
source_parsers = {
    '.md': 'myst_parser.sphinx_',
}

# MyST configuration
myst_enable_extensions = [
    "dollarmath",
    "amsmath",
    "deflist",
    "fieldlist",
    "html_admonition",
    "html_image",
    "colon_fence",
    "smartquotes",
    "replacements",
    "linkify",
    "strikethrough",
    "substitution",
    "tasklist",
]