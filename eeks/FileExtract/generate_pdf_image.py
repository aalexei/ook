from ook_core.eek import Eek
import logging
import os, subprocess

class generateFileImageEek(Eek):
    type = "Extract Other"
    priority = 1.1

    def run(self, sourcepath, textpath):

        if sourcepath.suffix=='.pdf':
            imagepath = sourcepath.parent/"page1.png"

            subprocess.call(["mudraw", "-o", imagepath.as_posix(), "-r", "60", "-g", sourcepath.as_posix(), "1"])
            
        return {}
