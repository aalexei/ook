from ook_core.eek import Eek
import os, subprocess, re

# ISO 26324 Summary (https://www.doi.org/doi_handbook/)
# DOI Structure: prefix/suffix
# There is no defined limit on the length of the DOI name, or of the DOI prefix or DOI suffix.
# The DOI name is case-insensitive and can incorporate any printable characters from the legal graphic characters of Unicode
# (Case insensitivity for DOI names applies only to ASCII characters)
#
# Prefix
# The prefix denotes a unique naming authority
# The DOI prefix shall be composed of a directory indicator followed by a registrant code.
# These two components shall be separated by a full stop (period).
# The directory indicator shall be "10". The registrant code may be further divided into sub-elements
# for administrative convenience if desired. Each sub-element of the registrant code shall be preceded by a full stop.
# slash and dot are "reserved characters" (prefix only)
# Over 260,000 DOI name prefixes within the DOI System (2019 https://www.doi.org/factsheets/DOIKeyFacts.html)
#
#
# Suffix
# The suffix is any unique string chosen by the registrant
#
#
# A DOI name may be represented as a URL prefacing the string with https://doi.org/
# (or the supported but deprecated http://dx.doi.org)
# Some characters may be encoded in URL e.g. 10.1006/rwei.1999".0001 as doi.org/10.1006/rwei.1999%22.0001
# Hexadecimal (%) encoding must be used for characters in a DOI that are not allowed, or have other meanings, in URLs

def extractDOI(fulltext):

    extractDOI = re.search('(?<=doi)/?:?\s?[0-9\.]{7}/\S*[0-9]', fulltext.lower().replace('&#338;','-'))
    if not extractDOI :
        extractDOI = re.search('(?<=doi).?10.1073/pnas\.\d+', fulltext.lower().replace('pnas','/pnas')) # PNAS fix
    if not extractDOI :
        extractDOI = re.search('10\.1083/jcb\.\d{9}', fulltext.lower()) # JCB fix
    if not extractDOI :
        extractDOI = re.search('(?<=doi.org/)10\.\d{4}/\S*[0-9]', fulltext.lower()) # NJP and others

    if extractDOI :
        cleanDOI = extractDOI.group(0).replace(':','').replace(' ','')
        if re.search('^/', cleanDOI) :
            cleanDOI = cleanDOI[1:]

        if re.search('^10.1096', cleanDOI) : # FABSE J fix
            cleanDOI = cleanDOI[:20]

        if re.search('^10.1083', cleanDOI) : # JCB second fix
            cleanDOI = cleanDOI[:21]

        if len(cleanDOI) > 40 :
            cleanDOItemp = re.sub(r'\d\.\d', '000', cleanDOI)
            reps = {'.':'A', '-':'0'}
            # cleanDOItemp = replace_all(cleanDOItemp[8:], reps)
            digitStart = 0
            for i in range(len(cleanDOItemp)) :
                if cleanDOItemp[i].isdigit() :
                    digitStart = 1
                if cleanDOItemp[i].isalpha() and digitStart :
                    break

            cleanDOI = cleanDOI[0:(8+i)]

        cleanDOI = cleanDOI.strip()

        return {'doi':cleanDOI}
    else:
        return {}


class identifyDOIEek(Eek):
    type = "File Inspection"
    priority = 1.3

    def run(self, sourcepath, textpath):

        data = {}
        if textpath.exists():

            # read only the beginning of the file (roughly first couple of pages)
            with textpath.open(errors='ignore') as fp:
                # read only the beginning of the file
                fulltext = fp.read(8000)

            data = extractDOI(fulltext)
            # extractDOI = re.search('(?<=doi)/?:?\s?[0-9\.]{7}/\S*[0-9]', fulltext.lower().replace('&#338;','-'))
            # if not extractDOI :
            #     extractDOI = re.search('(?<=doi).?10.1073/pnas\.\d+', fulltext.lower().replace('pnas','/pnas')) # PNAS fix
            # if not extractDOI :
            #     extractDOI = re.search('10\.1083/jcb\.\d{9}', fulltext.lower()) # JCB fix
            # if not extractDOI :
            #     extractDOI = re.search('(?<=doi.org/)10\.\d{4}/\S*[0-9]', fulltext.lower()) # NJP and others

            # if extractDOI :
            #     cleanDOI = extractDOI.group(0).replace(':','').replace(' ','')
            #     if re.search('^/', cleanDOI) :
            #         cleanDOI = cleanDOI[1:]

            #     if re.search('^10.1096', cleanDOI) : # FABSE J fix
            #         cleanDOI = cleanDOI[:20]

            #     if re.search('^10.1083', cleanDOI) : # JCB second fix
            #         cleanDOI = cleanDOI[:21]

            #     if len(cleanDOI) > 40 :
            #         cleanDOItemp = re.sub(r'\d\.\d', '000', cleanDOI)
            #         reps = {'.':'A', '-':'0'}
            #         # cleanDOItemp = replace_all(cleanDOItemp[8:], reps)
            #         digitStart = 0
            #         for i in range(len(cleanDOItemp)) :
            #             if cleanDOItemp[i].isdigit() :
            #                 digitStart = 1
            #             if cleanDOItemp[i].isalpha() and digitStart :
            #                 break

            #         cleanDOI = cleanDOI[0:(8+i)]

            #     cleanDOI = cleanDOI.strip()

            #     return {'doi':cleanDOI}

        return data
