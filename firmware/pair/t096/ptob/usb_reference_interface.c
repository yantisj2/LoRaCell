/* Adapted from PToB for the T096 LoRaCell bench. See provenance.md. */
/* SPDX-License-Identifier: Apache-2.0
 * API-access milestone: one vendor interface, zero dedicated endpoints.
 * Explicit R2_USB_SOF_PROBE additionally exposes a raw EP0 IN diagnostic.
 * Neither profile exports a source map or clock authority.
 * The existing CDC and USB driver remain their sole resource owners.
 */
#include <zephyr/usb/usb_device.h>

USBD_CLASS_DESCR_DEFINE(primary, 1) struct usb_if_descriptor r2_usb_reference_descriptor = {
 .bLength=sizeof(struct usb_if_descriptor), .bDescriptorType=USB_DESC_INTERFACE,
 .bInterfaceNumber=0, .bAlternateSetting=0, .bNumEndpoints=0,
 .bInterfaceClass=USB_BCC_VENDOR, .bInterfaceSubClass=0x54, .bInterfaceProtocol=1,
 .iInterface=0,
};
static void interface_config(struct usb_desc_header *head,uint8_t number)
{
 (void)head;r2_usb_reference_descriptor.bInterfaceNumber=number;
}
USBD_DEFINE_CFG_DATA(r2_usb_reference_config) = {
 .usb_device_description=NULL,
 .interface_config=interface_config,
 .interface_descriptor=&r2_usb_reference_descriptor,
 .cb_usb_status=NULL,
 .interface={.class_handler=NULL,.custom_handler=NULL,.vendor_handler=NULL},
 .num_endpoints=0,.endpoint=NULL,
};
