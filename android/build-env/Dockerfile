# Throwaway Android build environment: JDK 17, Android SDK 35, Gradle.
FROM debian:bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jdk-headless unzip wget ca-certificates && rm -rf /var/lib/apt/lists/*
ENV ANDROID_HOME=/opt/android ANDROID_SDK_ROOT=/opt/android GRADLE_HOME=/opt/gradle
RUN mkdir -p $ANDROID_HOME/cmdline-tools && cd /tmp && wget -q https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip \
 && unzip -q commandlinetools-linux-11076708_latest.zip -d $ANDROID_HOME/cmdline-tools && mv $ANDROID_HOME/cmdline-tools/cmdline-tools $ANDROID_HOME/cmdline-tools/latest \
 && rm commandlinetools-linux-11076708_latest.zip
RUN yes | $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --licenses >/dev/null \
 && $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager "platforms;android-35" "build-tools;35.0.0" "platform-tools" >/dev/null
RUN cd /tmp && wget -q https://services.gradle.org/distributions/gradle-8.11.1-bin.zip && unzip -q gradle-8.11.1-bin.zip -d /opt \
 && mv /opt/gradle-8.11.1 /opt/gradle && rm gradle-8.11.1-bin.zip
ENV PATH=/opt/gradle/bin:$PATH
