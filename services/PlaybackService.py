import random
import re
import subprocess
import uuid
import logging
from copy import copy
from typing import List
from psutil import Popen

from grdUtil.BashColor import BashColor
from grdUtil.DateTimeUtil import getDateTime
from grdUtil.InputUtil import getIdsFromInput, isNumber, sanitize
from grdUtil.PrintUtil import printLists, printS, printStack

from Commands import Commands
from enums.StreamSourceType import StreamSourceType, StreamSourceTypeUtil
from model.PlaybackInput import PlaybackInput
from model.Playlist import Playlist
from model.QueueStream import QueueStream
from services.PlaylistService import PlaylistService
from services.QueueStreamService import QueueStreamService
from services.StreamSourceService import StreamSourceService
from Settings import Settings

logger = logging.getLogger(__name__)


class PlaybackService():
    commands = Commands()
    settings = Settings()
    playlistService = PlaylistService()
    queueStreamService = QueueStreamService()
    streamSourceService = StreamSourceService()
    storagePath: str = None
    quitInputs: List[str] = None
    quitWatchedInputs: List[str] = None
    skipInputs: List[str] = None
    repeatInputs: List[str] = None
    listPlaylistInputs: List[str] = None
    addToInputs: List[str] = None
    circumventRestricted: List[str] = None
    printDetailsInputs: List[str] = None
    nextInputs: List[str] = None
    printHelpInputs: List[str] = None

    def __init__(self):
        self.storagePath = self.settings.localStoragePath
        self.quitInputs = self.commands.quitArguments
        self.quitWatchedInputs = self.commands.quitWatchedArguments
        self.skipInputs = self.commands.skipArguments
        self.repeatInputs = self.commands.repeatArguments
        self.listPlaylistInputs = self.commands.listPlaylistArguments
        self.addToInputs = self.commands.addCurrentToPlaylistArguments
        self.circumventRestricted = self.commands.circumventRestricted
        self.printDetailsInputs = self.commands.printPlaybackDetailsArguments
        self.nextInputs = self.commands.nextArguments
        self.printHelpInputs = self.commands.printPlaybackHelpArguments

    def play(self, playlistId: str, startIndex: int = 0, shuffle: bool = False, repeatPlaylist: bool = False) -> bool:
        """
        Start playing streams from this playlist.

        Args:
            playlistId (str): ID of playlist to play from.
            startIndex (int): Index to start playing from.
            shuffle (bool): Shuffle videos.
            repeatPlaylist (bool): repeat playlist once it reaches the end.

        Returns:
            bool: Finished successfully.
        """

        playlist = self.playlistService.get(playlistId)
        if(playlist == None):
            logger.warning("Playlist with ID %s was not found.", playlistId)
            return False

        if(len(playlist.streamIds) == 0):
            logger.info("No streams found in %s. Ending playback.", playlist.name)
            printS("No streams found in \"", playlist.name, "\". Ending playback.")
            return False

        streams = []
        rawStreams = self.playlistService.getStreamsByPlaylistId(playlist.id)

        if(len(rawStreams) == 0):
            logger.warning("Playlist \"%s\" has %s streams, but they could not be found in database (they may have been removed). Ending playback.", playlist.name, len(streams))
            return False

        streams = rawStreams[startIndex:]
        if(shuffle):
            random.shuffle(streams)

        printS("Playing ", playlist.name, " (", len(streams),  " streams total).")
        printS("Starting at stream number: ", (startIndex + 1), ", shuffle is ", ("on" if shuffle else "off"), ", repeat playlist is ", ("on" if repeatPlaylist else "off"), ", played videos set to watched is ", ("on" if self.settings.playedAlwaysWatched else "off"), ".")

        playResult = 0
        try:
            if(True): # Play in CLI mode
                playResult = self.playCli(playlist, streams)
        except Exception:
            printStack(doPrint = self.settings.debug)
            
        resultPrint = ""
        if(self.settings.playedAlwaysWatched):
            resultPrint = f", {playResult}/{len(playlist.streamIds)} QueueStreams watched"
            
        logger.info("Playlist %s finished%s.", playlist.name, resultPrint)
        printS("Playlist \"", playlist.name, "\" finished", resultPrint, ".")

        if(repeatPlaylist):
            return self.play(playlistId, startIndex, shuffle, repeatPlaylist)

        return True
    
    def playCli(self, playlist: Playlist, streams: List[QueueStream]) -> int:
        """
        Use CLI when playing from playback.

        Args:
            playlist (Playlist): Playlist which is currently playing.
            streams (List[QueueStream]): QueueStreams to play from Playlist playlist.

        Returns:
            int: Number of streams watched.
        """
        
        nWatched = 0
        if(len(streams) == 0):
            logger.info("Stream queue is empty.")
            printS("Stream queue is empty.", color = BashColor.OKGREEN)
            return nWatched
        
        streamsToSkip = 0
        streamsIndex = playlist.streamIds.index(streams[0].id)
        for i, stream in enumerate(streams):
            streamsIndex += 1
            
            if(streamsToSkip > 0):
                streamsToSkip = streamsToSkip - 1
                logger.info("Skipping %s.", stream.name)
                printS("Skipping \"", stream.name, "\".", color = BashColor.OKGREEN)
                continue
            
            if(stream.watched != None and not playlist.playWatchedStreams):
                checkLogsMessage = " Check your logs (" + self.settings.watchedLogFilepath + ") for date/time watched." if self.settings.logWatched else " Logging is disabled and date/time watched is not available."
                logger.info("Stream %s (ID: %s) has been marked as watched.", stream.name, stream.id)
                printS("Stream \"", stream.name, "\" (ID: ", stream.id, ") has been marked as watched.", checkLogsMessage, color = BashColor.WARNING)
                continue

            subprocessStream = None
            if(stream.isWeb):
                subprocessStream = self.openQueueStreamBrowser(stream.uri)
            else:
                # TODO
                logger.warning("Non-web stream not supported, skipping %s.", stream.name)
                printS("Non-web streams currently not supported, skipping video ", stream.name, color = BashColor.FAIL)
                continue

            padI = str(streamsIndex).rjust(4, " ")
            printS(padI, " - Now playing \"", stream.name, "\"...", color = BashColor.BOLD)
            printS("\tThis is the last stream in this playback, press enter to finish.", color = BashColor.WARNING, doPrint = ((i + 1) >= len(streams)))
            inputHandling = self.handlePlaybackInput(playlist, stream)
            if(inputHandling == 0):
                logger.warning("An error occurred while parsing inputs.")
                printS("An error occurred while parsing inputs.", color = BashColor.FAIL)
                return False
            elif(inputHandling.code == 1):
                pass
            elif(inputHandling.code == 2):
                streamsToSkip = inputHandling.nSkip
                continue
            elif(inputHandling.code == 3):
                break
            
            # subprocessStream.terminate() # TODO Doesn't seem to work with browser, at least not new tabs
            
            now = getDateTime()
            if(self.settings.logWatched and len(self.settings.watchedLogFilepath) > 0):
                logLine = f"{str(now)} - Playlist \"{playlist.name}\" (ID: {playlist.id}), watched video \"{stream.name}\" (ID: {stream.id})\n" 
                with open(self.settings.watchedLogFilepath, "a") as file:
                    file.write(logLine)
                    
            if(self.settings.playedAlwaysWatched):
                stream.watched = now
                
                updateSuccess = self.queueStreamService.update(stream)
                if(updateSuccess):
                    nWatched += 1
                else:
                    logger.warning("%s could not be updated as watched.", stream.name)
                    printS("\"", stream.name, "\" could not be updated as watched.", color=BashColor.ERROR)
            
            if(inputHandling.code == 4):
                break
            
        return nWatched
    
    def openQueueStreamBrowser(self, url: str) -> Popen:
        """
        Open a URL in the browser.

        Args:
            url (str): url to open.

        Returns:
            Popen: PID if new process created. (?)
        """

        if(self.settings.browserName):
            startCommand = f"call start {self.settings.browserName} /new-tab {url}"
        else:
            startCommand = f"call start {url}"

        try:
            process = subprocess.Popen(startCommand, stdout=subprocess.PIPE, shell=True)
            return process
        except Exception as e:
            logger.error("%s could not be opened: %s", url, e)
            printS(url, " could not be opened: ", str(e), color=BashColor.ERROR)
            return None

    def handlePlaybackInput(self, playlist: Playlist, stream: QueueStream) -> PlaybackInput:
        """
        Handles user input and returns an int code for what the calling method should do regarding it's own loop.
        
        Args:
            playlist (Playlist): Playlist currently playing.
            stream (QueueStream): QueueStream currently playing.
            
        Return codes: 
        0 - Error, internal loop failed to return any other code.
        1 - No action needed, parent loop should be allowed to finish as normal.
        2 - continue parent loop.
        3 - break parent loop.
        4 - break parent loop later.
        
        Returns:
            PlaybackInput: Object with code and other arguments.
        """
        
        while 1: # Infinite loop until a return is hit
            inputMessage = "\tAwaiting input: "
            self.quitInputs.append("quit") # Ensure quit and help always available
            self.printHelpInputs.append("help")
            inputArgs = sanitize(input(inputMessage).strip(), mode = 2)
                
            if(inputArgs == ""):
                return PlaybackInput(1)
            
            elif((len(self.skipInputs) > 0 and inputArgs in self.skipInputs) or (" " in inputArgs and inputArgs.split(" ")[0] in self.skipInputs)):
                if(" " not in inputArgs):
                    printS("Skipping stream...", color = BashColor.OKGREEN)
                    return PlaybackInput(2, 0)
                
                nSkip = inputArgs.split(" ")[1]
                if(len(nSkip) > 0 and isNumber(nSkip, intOnly = True)):
                    nSkipInt = int(nSkip)
                    if(nSkipInt <= 0):
                        logger.warning("Cannot skip 0 or fewer streams.")
                        printS("Cannot not skip 0 or fewer streams.", color = BashColor.FAIL)
                        continue
                    
                    printS("Skipping ", nSkipInt, " stream(s)...", color = BashColor.OKGREEN)
                    return PlaybackInput(2, nSkipInt - 1)
                else:
                    logger.warning("Could not skip multiple streams, %s is not a number.", nSkip)
                    printS("Could not skip multiple streams, \"", nSkip, "\" is not a number.", color = BashColor.FAIL)
                    continue
            
            elif(len(self.quitInputs) > 0 and inputArgs in self.quitInputs):
                return PlaybackInput(3)
            
            elif(len(self.quitWatchedInputs) > 0 and inputArgs in self.quitWatchedInputs):
                return PlaybackInput(4)
            
            elif(len(self.repeatInputs) > 0 and inputArgs in self.repeatInputs):
                printS("Repeating.", color = BashColor.OKGREEN)
                self.playCli(playlist, [stream]) # A little weird with prints and continuing but it works
            
            elif(len(self.listPlaylistInputs) > 0 and inputArgs in self.listPlaylistInputs):
                result = self.playlistService.getAllSorted()
                if(len(result) > 0):
                    nPlaylists = len(result)
                    title = "\t" + str(nPlaylists) + " Playlist(s)."
                    
                    data = []
                    for (i, entry) in enumerate(result):
                        favorite = " "
                        if(entry.favorite):
                            favorite = "*"
                            
                        padI = str(i + 1).rjust(4, " ")
                        data.append(padI + " - " + favorite + entry.summaryString())
                        
                    printLists([data], [title])
                else:
                    logger.warning("No Playlists found.")
                    printS("No Playlists found.", color = BashColor.WARNING)
            
            elif(len(self.addToInputs) > 0 and " " in inputArgs and inputArgs.split(" ")[0] in self.addToInputs):
                idsIndices = inputArgs.split(" ")[1:]
                crossAddPlaylistResult = self.addPlaybackStreamToPlaylist(stream, idsIndices)
                if(len(crossAddPlaylistResult) > 0):
                    printS("\"", stream.name, "\" added to \"", crossAddPlaylistResult[0].name, "\".", color = BashColor.OKGREEN)
                else:
                    logger.warning("%s could not be added to any playlists.", stream.name)
                    printS("\"", stream.name, "\" could not be added to any playlists.", color = BashColor.FAIL)
                
            elif(len(self.circumventRestricted) > 0 and inputArgs in self.circumventRestricted):
                self.openRestricted(stream)
            
            elif(len(self.printDetailsInputs) > 0 and inputArgs in self.printDetailsInputs):
                self.playlistService.printPlaylistDetails([playlist.id])
                
            elif(len(self.nextInputs) > 0 and inputArgs in self.nextInputs):
                streamStartIndex = playlist.streamIds.index(stream.id) + 1
                self.playlistService.printPlaylistShort([playlist.id], streamStartIndex = streamStartIndex)
                
            elif(len(self.printHelpInputs) > 0 and inputArgs in self.printHelpInputs):
                help = self.commands.getPlaylistArgumentsHelpString()
                printS(help)
                
            else:
                logger.warning("Argument(s) not recognized: %s", inputArgs)
                printS("Argument(s) not recognized: \"", inputArgs, "\". Try \"help\" for help.", color = BashColor.WARNING)
            
        return PlaybackInput(0)

    def addPlaybackStreamToPlaylist(self, queueStream: QueueStream, idsIndices: List[str]) -> List[Playlist]:
        """
        Add the QueueStream currently playing in playback, to another Playlist.

        Args:
            queueStream (QueueStream): QueueStream to add.
            idsIndices (List[str]): ID or index of Playlist to add stream to.

        Returns:
            Playlist: Updated Playlist the stream was added to.
        """
        
        result = []
        if(len(idsIndices) < 1):
            logger.warning("Missing arguments, cross-adding stream requires IDs of Playlists to add to.")
            printS("Missing arguments, cross-adding stream requires IDs of Playlists to add to.", color = BashColor.WARNING)
            return result
        
        ids = getIdsFromInput(idsIndices, self.playlistService.getAllIdsSorted(), self.playlistService.getAllSorted(), startAtZero = False, debug = self.settings.debug)
        if(len(ids) == 0):
            logger.warning("Failed to add cross-add streams, missing playlistIds or indices.")
            printS("Failed to add cross-add streams, missing playlistIds or indices.", color = BashColor.WARNING)
            return result
        
        for id in ids:
            newQueueStream = copy(queueStream)
            newQueueStream.id = str(uuid.uuid4())
            addResult = self.playlistService.addStreams(id, [newQueueStream])
            if(len(addResult) > 0):
                playlist = self.playlistService.get(id)
                result.append(playlist)
        
        return result

    def getRestrictCircumventedUrl(self, queueStream: QueueStream) -> bool:
        """
        Get URL that can circumvent restricted content on for example YouTube.

        Args:
            queueStream (QueueStream): QueueStream to circumvent.

        Returns:
            str | None: Circumvented URL.
        """
        
        if(not queueStream.isWeb):
            return None
        
        streamSourceType = StreamSourceTypeUtil.strToStreamSourceType(queueStream.uri)
        match streamSourceType.value:
            case StreamSourceType.YOUTUBE:
                id = self.getYouTubeId(queueStream.uri)
                return f"https://www.nsfwyoutube.com/watch?v={id}"
            case _:
                return None

    def openRestricted(self, queueStream: QueueStream) -> bool:
        """
        Circumvent the restrictions on videos, for example age restriction on YouTube, which blocks watching if the watcher is not logged in.

        Args:
            queueStream (QueueStream): QueueStream to watch.

        Returns:
            bool: Result of circumvent.
        """
        
        streamSourceType = StreamSourceTypeUtil.strToStreamSourceType(queueStream.uri)
        circumventedUrl = self.getRestrictCircumventedUrl(queueStream)
        if(circumventedUrl):
            self.openQueueStreamBrowser(circumventedUrl)
            return True
        else:
            sourceType = streamSourceType.name.capitalize()
            logger.warning("No circumvent implemented for %s.", sourceType)
            printS("No circumvent implemented for ", sourceType, ".", color = BashColor.WARNING)
        
        return False

    def getYouTubeId(self, url: str) -> str:
        """
        Get YouTube ID from URL.

        Args:
            url (str): URL with ID to get.

        Returns:
            str | None: ID if URL is valid format.
        """
        
        if("youtu.be/" in url):
            result = re.search(r"youtu\.be\/(\w+)", url)
            if(result):
                return result.group(1)
        elif("youtube.com/watch?v=" in url):
            result = re.search(r"\/watch\?v=(\w+)", url)
            if(result):
                return result.group(1)
        
        return None

    def mapUrlToEmbeddedUrl(self, queueStream: QueueStream) -> str:
        """
        Map URI of a source to an embedded URI playable from an HTML element.

        Args:
            queueStream (QueueStream): QueueStream with URL to map.

        Returns:
            str | None: URL for embedded player, else None.
        """
        
        if queueStream.streamSourceId:
            streamSource = self.streamSourceService.get(queueStream.streamSourceId)

            if streamSource:
                try:
                    streamSourceType = StreamSourceTypeUtil.strToStreamSourceType(queueStream.uri)
                    match streamSourceType.value:
                        case StreamSourceType.YOUTUBE:
                            return f"https://www.youtube.com/embed/{queueStream.remoteId}"
                        case StreamSourceType.ODYSEE:
                            videoIdSplit = queueStream.uri.split("https://odysee.com/")
                            return f"https://odysee.com/$/embed/{videoIdSplit[1]}"
                        case _:
                            pass
                except Exception:
                    pass

        uri = queueStream.uri or ""
        if "youtube.com/watch?v=" in uri or "youtu.be/" in uri:
            ytId = self.getYouTubeId(uri)
            if ytId:
                return f"https://www.youtube.com/embed/{ytId}"
        elif "odysee.com/" in uri:
            prefix = "https://odysee.com/"
            if prefix in uri:
                videoIdSplit = uri.split(prefix)
                if len(videoIdSplit) > 1 and videoIdSplit[1]:
                    return f"https://odysee.com/$/embed/{videoIdSplit[1]}"

        return None