#include "osdepend.h"
#include "render.h"
#include "clifront.h"
#include "mame.h"
#include "inptport.h"
#include <stdlib.h>
int main(int argc, char *argv[]) { return cli_execute(argc, argv, NULL); }
void osd_init(running_machine *machine) {}
void osd_update(running_machine *machine, int skip_redraw) {}
void osd_update_audio_stream(running_machine *machine, INT16 *buffer, int samples_this_frame) {}
void osd_set_mastervolume(int attenuation) {}
void osd_customize_inputport_list(input_port_default_entry *defaults) {}
void osd_wait_for_debugger(void) {}

/* synchronous work-queue stubs for the host link test */
struct _osd_work_queue { int dummy; };
struct _osd_work_item { void *result; };
osd_work_queue *osd_work_queue_alloc(int flags) { return calloc(1, sizeof(osd_work_queue)); }
int osd_work_queue_items(osd_work_queue *queue) { return 0; }
int osd_work_queue_wait(osd_work_queue *queue, osd_ticks_t timeout) { return TRUE; }
void osd_work_queue_free(osd_work_queue *queue) { free(queue); }
osd_work_item *osd_work_item_queue_multiple(osd_work_queue *queue, osd_work_callback callback, INT32 numitems, void *parambase, INT32 paramstep, UINT32 flags)
{
	osd_work_item *item = calloc(1, sizeof(*item));
	INT32 i;
	for (i = 0; i < numitems; i++)
		item->result = callback((UINT8 *)parambase + i * paramstep, 0);
	return item;
}
int osd_work_item_wait(osd_work_item *item, osd_ticks_t timeout) { return TRUE; }
void *osd_work_item_result(osd_work_item *item) { return item->result; }
void osd_work_item_release(osd_work_item *item) { free(item); }
