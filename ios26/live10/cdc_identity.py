"""Bounded descriptor recognition for a FAT stream already passing through nximage.check."""
import re


class Identity:
    # Kernel string literals. No filename, executable data or boot options are accepted here.
    MODEL=re.compile(rb'\x00NX721J RAM([1-9][0-9]{0,3}) CDC\x00')
    SERIAL=re.compile(rb'\x00NX([1-9][0-9]{0,3})([0-9A-F]{32})\x00')

    def __init__(self, require, trial=None):
        self.require=require
        self.tail=b''
        self.model=[]
        self.serial=[]
        self.binary=bytes.fromhex(trial) if trial else None
        self.copies=0

    def update(self, data):
        joint=self.tail+data
        for rx, found in ((self.MODEL,self.model),(self.SERIAL,self.serial)):
            for m in rx.finditer(joint):
                if m.end()>len(self.tail):
                    self.require(not found,'Ambiguous embedded CDC identity')
                    found.append(m.groups())
        if self.binary:
            self.copies+=joint[max(0,len(self.tail)-15):].count(self.binary)
        self.tail=joint[-64:]

    def result(self):
        if not self.model and not self.serial and not self.binary:
            return {}
        self.require(self.model and self.serial and self.model[0][0]==self.serial[0][0],
                     'Incomplete or conflicting embedded CDC identity')
        revision, code=self.serial[0]
        trial=code.decode('ascii').lower()
        self.require(trial!='0'*32, 'Blank CDC trial')
        if self.binary:
            self.require(self.copies==1 and bytes.fromhex(trial)==self.binary,
                         'Kernel trial differs from USB serial')
        return dict(cdc_trial=trial,cdc_serial=(b'NX'+revision+code).decode('ascii'))
