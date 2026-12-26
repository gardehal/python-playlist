import os
import shutil

from dotenv import load_dotenv
from grdUtil.BashColor import BashColor
from grdUtil.PrintUtil import asTable, printS
from grdUtil.StrUtil import joinAsString

load_dotenv()

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

class Settings():
    debug: bool = None
    debugTools: bool = None
    logLevel: str = None
    invalidLogLevel: str = None
    localStoragePath: str = None
    logWatched: str = None
    downloadWebStreams: bool = None
    removeWatchedOnFetch: bool = None
    playedAlwaysWatched: bool = None
    watchedLogFilepath: str = None
    logDirPath: str = None
    browserName: str = None
    fetchLimitSingleSource: int = None
    inputDatetimeFormat: str = None
    defaultPlaylistId: str = None
    
    def __init__(self):
        envFilePath = ".env"
        envFilePathExample = ".env-example"
        if(not os.path.exists(envFilePath) and os.path.exists(envFilePathExample)):
            shutil.copy2(envFilePathExample, envFilePath)
            printS("Created a setting file, ", envFilePath, ", you may want to update some of the settings for security purposes according to the installation guide in README.md.\n\n", color = BashColor.OKGREEN)

        self.debug = os.environ.get("DEBUG") == "True"
        self.debugTools = os.environ.get("DEBUG_TOOLS") == "True"
        self.localStoragePath = os.environ.get("LOCAL_STORAGE_PATH")
        self.logWatched = os.environ.get("LOG_WATCHED") == "True"
        self.downloadWebStreams = os.environ.get("DOWNLOAD_WEB_STREAMS") == "True"
        self.removeWatchedOnFetch = os.environ.get("REMOVE_WATCHED_ON_FETCH") == "True"
        self.playedAlwaysWatched = os.environ.get("PLAYED_ALWAYS_WATCHED") == "True"
        self.watchedLogFilepath = os.environ.get("WATCHED_LOG_FILEPATH")
        self.logDirPath = os.environ.get("LOG_DIR_PATH")
        rawLogLevel = os.environ.get("LOG_LEVEL", "INFO").upper()
        self.logLevel = rawLogLevel if rawLogLevel in LOG_LEVELS else "INFO"
        self.invalidLogLevel = None if rawLogLevel in LOG_LEVELS else rawLogLevel
        self.browserName = os.environ.get("BROWSE_NAME")
        self.fetchLimitSingleSource =  int(os.environ.get("FETCH_LIMIT_SINGLE_SOURCE"))
        self.inputDatetimeFormat =  os.environ.get("INPUT_DATETIME_FORMAT")
        self.defaultPlaylistId =  os.environ.get("DEFAULT_PLAYLIST_ID")
    
    def getAllSettingsAsString(self) -> str:
        """
        Get settings in .env settings/secrets file.

        Returns:
            str: a string of all settings/secrets in project from .env.
        """

        return joinAsString("DEBUG: ", self.debug,
               "\n", "DEBUG_TOOLS: ", self.debugTools,
               "\n", "LOCAL_STORAGE_PATH: ", self.localStoragePath,
               "\n", "LOG_WATCHED: ", self.logWatched,
               "\n", "DOWNLOAD_WEB_STREAMS: ", self.downloadWebStreams,
               "\n", "REMOVE_WATCHED_ON_FETCH: ", self.removeWatchedOnFetch,
               "\n", "PLAYED_ALWAYS_WATCHED: ", self.playedAlwaysWatched,
               "\n", "WATCHED_LOG_FILEPATH: ", self.watchedLogFilepath,
               "\n", "LOG_DIR_PATH: ", self.logDirPath,
               "\n", "LOG_LEVEL: ", self.logLevel,
               "\n", "BROWSE_NAME: ", self.browserName,
               "\n", "FETCH_LIMIT_SINGLE_SOURCE: ", self.fetchLimitSingleSource,
               "\n", "INPUT_DATETIME_FORMAT: ", self.inputDatetimeFormat,
               "\n", "DEFAULT_PLAYLIST_ID: ", self.defaultPlaylistId)
        
    def getAllSettingsAsTable(self) -> str:
        """
        Get settings in .env settings/secrets file as a table.

        Returns:
            str: a string of all settings/secrets in project from .env as a table.
        """

        names = ["DEBUG",
            "DEBUG_TOOLS",
            "LOCAL_STORAGE_PATH", 
            "LOG_WATCHED", 
            "DOWNLOAD_WEB_STREAMS", 
            "REMOVE_WATCHED_ON_FETCH", 
            "PLAYED_ALWAYS_WATCHED", 
            "WATCHED_LOG_FILEPATH", 
            "LOG_DIR_PATH", 
            "LOG_LEVEL", 
            "BROWSE_NAME", 
            "FETCH_LIMIT_SINGLE_SOURCE", 
            "INPUT_DATETIME_FORMAT", 
            "DEFAULT_PLAYLIST_ID"]
        settings = [self.debug,
            self.debugTools,
            self.localStoragePath,
            self.logWatched,
            self.downloadWebStreams,
            self.removeWatchedOnFetch,
            self.playedAlwaysWatched,
            self.watchedLogFilepath,
            self.logDirPath,
            self.logLevel,
            self.browserName,
            self.fetchLimitSingleSource,
            self.inputDatetimeFormat,
            self.defaultPlaylistId]
        settingsStrings = [str(s) for s in settings]
        
        overlyComplicatedSettingsListList = []
        for i, name in enumerate(names):
            overlyComplicatedSettingsListList.append([name, settingsStrings[i]])
        overlyComplicatedSettingsLabels = ["Name                           ", "Value                                                         "]

        # ??? 
        # I blame asTable, needs fix for labels, but this could probably have been a list with a template for name and value like 
        # "| {name}{namePadding} - {setting}{settingPadding} |" or something equally dumb since there's no current column option for asTable, only rows
        return asTable(overlyComplicatedSettingsListList, overlyComplicatedSettingsLabels)
