FROM condaforge/miniforge3:latest

RUN conda install --yes --channel conda-forge pymeep h5py numpy matplotlib pyyaml \
    && conda clean --all --yes

WORKDIR /work
