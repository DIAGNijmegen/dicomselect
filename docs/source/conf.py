# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import os
import sys

from sphinx.application import Sphinx

sys.path.insert(0, os.path.abspath('../../'))
print(sys.path[0])

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = 'dicomselect'
copyright = '2024, C.R. Noordman'
author = 'C.R. Noordman'
release = '0.10.0'
html_baseurl = 'https://diagnijmegen.github.io/dicomselect/'

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.napoleon',
    'sphinx.ext.autodoc.typehints'
]

pygments_style = 'sphinx'
templates_path = ['_templates']
exclude_patterns = []
autodoc_typehints = "both"
autodoc_default_options = {
    'show-inheritance': False
}


# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'alabaster'
html_theme_options = {
    'globaltoc_maxdepth': -1,
    'globaltoc_collapse': False,
}
html_static_path = ['_static']
html_css_files = [
    'custom.css',
]
html_sidebars = {'**': ['globaltoc.html', 'searchbox.html', 'sidebar-extras.html']}


def skip_members(app: Sphinx, what: str, name: str, obj, skip: bool, options):
    doc = obj.__doc__
    has_docstring = doc is not None and len(doc.strip()) > 0

    if name.startswith('_'):  # always skip private methods
        return True

    if not has_docstring and isinstance(obj, property):  # do not skip empty public properties
        return False

    return doc is None or doc.strip() == "" or 'sphinx-skip' in doc


def setup(app: Sphinx):
    app.connect("autodoc-skip-member", skip_members)
