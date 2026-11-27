# test-only OSD (host build) used to check the mini subtarget links
TESTSRC = $(SRC)/osd/osdmini
TESTOBJ = $(OBJ)/osd/osdmini
OBJDIRS += $(TESTOBJ)
OSDCOREOBJS = \
	$(TESTOBJ)/minidir.o \
	$(TESTOBJ)/minifile.o \
	$(TESTOBJ)/minimisc.o \
	$(TESTOBJ)/minisync.o \
	$(TESTOBJ)/minitime.o \
	$(OBJ)/osd/osdtest/testcore.o
OSDOBJS = $(OBJ)/osd/osdtest/testmain.o
OBJDIRS += $(OBJ)/osd/osdtest
$(LIBOCORE): $(OSDCOREOBJS)
$(LIBOSD): $(OSDOBJS)
