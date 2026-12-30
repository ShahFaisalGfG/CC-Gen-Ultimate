# The container CC-Gen-Ultimate for Linux is built and tested in. Ubuntu 22.04's C library is old enough
# for every distribution the app supports. Its own Python is 3.10, so Python 3.12 is compiled from Ubuntu
# 24.04's source package, which Ubuntu keeps patched. One of its patches uses a header that pyexpat.c may
# include only with Py_BUILD_CORE_MODULE set, which Ubuntu's own build does.
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN printf 'deb-src http://archive.ubuntu.com/ubuntu noble main\ndeb-src http://archive.ubuntu.com/ubuntu noble-updates main\ndeb-src http://security.ubuntu.com/ubuntu noble-security main\n' > /etc/apt/sources.list.d/noble-src.list \
 && apt-get update && apt-get install -y --no-install-recommends \
    build-essential pkg-config dpkg-dev ca-certificates file patchelf \
    libssl-dev zlib1g-dev libbz2-dev liblzma-dev libffi-dev libsqlite3-dev libreadline-dev uuid-dev \
    dbus xvfb xauth desktop-file-utils squashfs-tools libgomp1 \
    libgl1 libegl1 libopengl0 libglib2.0-0 libdbus-1-3 libfontconfig1 libfreetype6 libxkbcommon0 libxkbcommon-x11-0 \
    libx11-xcb1 libxrandr2 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
    libxcb-shape0 libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libwayland-client0 libwayland-cursor0 \
    libwayland-egl1 libpulse0 libasound2 libva2 libva-drm2 libva-x11-2 libdrm2 libgbm1

RUN mkdir /tmp/python && cd /tmp/python && apt-get source python3.12 && cd python3.12-* \
 && sed -i '1i #define Py_BUILD_CORE_MODULE 1' Modules/pyexpat.c \
 && mkdir -p /opt/python && cp Lib/ensurepip/_bundled/pip-*.whl /opt/python/ \
 && ./configure --prefix=/opt/python --enable-shared --without-ensurepip \
        LDFLAGS="-Wl,-rpath,/opt/python/lib" > /tmp/configure.log \
 && (make -j4 > /tmp/make.log 2>&1 && make altinstall > /tmp/install.log 2>&1 || { tail -n 25 /tmp/make.log; tail -n 25 /tmp/install.log; exit 1; }) \
 && ln -s python3.12 /opt/python/bin/python3 && rm -rf /tmp/python /opt/python/lib/python3.12/test

ENV PATH=/opt/python/bin:$PATH
COPY requirements.txt constraints.txt /tmp/
# Ubuntu's Python leaves pip out of its install; its source still carries pip's package, which runs as it is.
# PyTorch comes from its own index, whose processor build has no NVIDIA libraries (gigabytes) in it.
RUN echo /opt/python/lib > /etc/ld.so.conf.d/python.conf && ldconfig \
 && PYTHONPATH=$(ls /opt/python/pip-*.whl) python3 -m pip install --no-cache-dir --root-user-action=ignore /opt/python/pip-*.whl \
 && python3 -m pip install --no-cache-dir --root-user-action=ignore --index-url https://download.pytorch.org/whl/cpu \
        torch==2.8.0+cpu torchaudio==2.8.0+cpu
# llama.cpp's prebuilt Linux library needs musl, which none of the supported distributions use, so it is compiled
# here, for any processor with AVX2 instead of this one.
RUN CMAKE_ARGS="-DGGML_NATIVE=OFF" CMAKE_BUILD_PARALLEL_LEVEL=4 python3 -m pip install --no-cache-dir \
        --root-user-action=ignore --no-binary llama-cpp-python -c /tmp/constraints.txt llama-cpp-python \
 && python3 -c "import llama_cpp"
RUN python3 -m pip install --no-cache-dir --root-user-action=ignore -r /tmp/requirements.txt pyinstaller==6.22.3 -c /tmp/constraints.txt
# What an AppImage starts with: it mounts the app packed behind it (https://github.com/AppImage/type2-runtime).
ADD --chmod=644 --checksum=sha256:2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d \
    https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 /opt/appimage-runtime
RUN useradd -m -s /bin/bash tester
WORKDIR /src
