/*
 * This file is part of the libopencm3 project.
 *
 * Copyright (C) 2010 Gareth McMullin <gareth@blacksphere.co.nz>
 *
 * This library is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This library is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this library.  If not, see <http://www.gnu.org/licenses/>.
 */

#include <stdlib.h>
#include <libopencm3/stm32/rcc.h>
#include <libopencm3/stm32/gpio.h>
#include <libopencm3/usb/usbd.h>
#include <libopencm3/usb/cdc.h>

static const struct usb_device_descriptor dev = {
	.bLength = USB_DT_DEVICE_SIZE,
	.bDescriptorType = USB_DT_DEVICE,
	.bcdUSB = 0x0200,
	.bDeviceClass = USB_CLASS_CDC,
	.bDeviceSubClass = 0,
	.bDeviceProtocol = 0,
	.bMaxPacketSize0 = 64,
	.idVendor = 0x0483,
	.idProduct = 0x5740,
	.bcdDevice = 0x0200,
	.iManufacturer = 1,
	.iProduct = 2,
	.iSerialNumber = 3,
	.bNumConfigurations = 1,
};

/*
 * This notification endpoint isn't implemented. According to CDC spec its
 * optional, but its absence causes a NULL pointer dereference in Linux
 * cdc_acm driver.
 */
static const struct usb_endpoint_descriptor comm_endp[] = {{
	.bLength = USB_DT_ENDPOINT_SIZE,
	.bDescriptorType = USB_DT_ENDPOINT,
	.bEndpointAddress = 0x83,
	.bmAttributes = USB_ENDPOINT_ATTR_INTERRUPT,
	.wMaxPacketSize = 16,
	.bInterval = 255,
}};

static const struct usb_endpoint_descriptor data_endp[] = {{
	.bLength = USB_DT_ENDPOINT_SIZE,
	.bDescriptorType = USB_DT_ENDPOINT,
	.bEndpointAddress = 0x01,
	.bmAttributes = USB_ENDPOINT_ATTR_BULK,
	.wMaxPacketSize = 64,
	.bInterval = 1,
}, {
	.bLength = USB_DT_ENDPOINT_SIZE,
	.bDescriptorType = USB_DT_ENDPOINT,
	.bEndpointAddress = 0x82,
	.bmAttributes = USB_ENDPOINT_ATTR_BULK,
	.wMaxPacketSize = 64,
	.bInterval = 1,
}};

static const struct {
	struct usb_cdc_header_descriptor header;
	struct usb_cdc_call_management_descriptor call_mgmt;
	struct usb_cdc_acm_descriptor acm;
	struct usb_cdc_union_descriptor cdc_union;
} __attribute__((packed)) cdcacm_functional_descriptors = {
	.header = {
		.bFunctionLength = sizeof(struct usb_cdc_header_descriptor),
		.bDescriptorType = CS_INTERFACE,
		.bDescriptorSubtype = USB_CDC_TYPE_HEADER,
		.bcdCDC = 0x0110,
	},
	.call_mgmt = {
		.bFunctionLength = 
			sizeof(struct usb_cdc_call_management_descriptor),
		.bDescriptorType = CS_INTERFACE,
		.bDescriptorSubtype = USB_CDC_TYPE_CALL_MANAGEMENT,
		.bmCapabilities = 0,
		.bDataInterface = 1,
	},
	.acm = {
		.bFunctionLength = sizeof(struct usb_cdc_acm_descriptor),
		.bDescriptorType = CS_INTERFACE,
		.bDescriptorSubtype = USB_CDC_TYPE_ACM,
		.bmCapabilities = 0,
	},
	.cdc_union = {
		.bFunctionLength = sizeof(struct usb_cdc_union_descriptor),
		.bDescriptorType = CS_INTERFACE,
		.bDescriptorSubtype = USB_CDC_TYPE_UNION,
		.bControlInterface = 0,
		.bSubordinateInterface0 = 1, 
	 }
};

static const struct usb_interface_descriptor comm_iface[] = {{
	.bLength = USB_DT_INTERFACE_SIZE,
	.bDescriptorType = USB_DT_INTERFACE,
	.bInterfaceNumber = 0,
	.bAlternateSetting = 0,
	.bNumEndpoints = 1,
	.bInterfaceClass = USB_CLASS_CDC,
	.bInterfaceSubClass = USB_CDC_SUBCLASS_ACM,
	.bInterfaceProtocol = USB_CDC_PROTOCOL_AT,
	.iInterface = 0,

	.endpoint = comm_endp,

	.extra = &cdcacm_functional_descriptors,
	.extralen = sizeof(cdcacm_functional_descriptors)
}};

static const struct usb_interface_descriptor data_iface[] = {{
	.bLength = USB_DT_INTERFACE_SIZE,
	.bDescriptorType = USB_DT_INTERFACE,
	.bInterfaceNumber = 1,
	.bAlternateSetting = 0,
	.bNumEndpoints = 2,
	.bInterfaceClass = USB_CLASS_DATA,
	.bInterfaceSubClass = 0,
	.bInterfaceProtocol = 0,
	.iInterface = 0,

	.endpoint = data_endp,
}};

static const struct usb_interface ifaces[] = {{
	.num_altsetting = 1,
	.altsetting = comm_iface,
}, {
	.num_altsetting = 1,
	.altsetting = data_iface,
}};

static const struct usb_config_descriptor config = {
	.bLength = USB_DT_CONFIGURATION_SIZE,
	.bDescriptorType = USB_DT_CONFIGURATION,
	.wTotalLength = 0,
	.bNumInterfaces = 2,
	.bConfigurationValue = 1,
	.iConfiguration = 0,
	.bmAttributes = 0x80,
	.bMaxPower = 0x32,

	.interface = ifaces,
};

static const char *usb_strings[] = {
	"STM32 LCD",
	"LCD USB Serial",
	"LCD001",
};

/* Buffer to be used for control requests. */
uint8_t usbd_control_buffer[128];

static enum usbd_request_return_codes cdcacm_control_request(usbd_device *usbd_dev, struct usb_setup_data *req, uint8_t **buf,
		uint16_t *len, void (**complete)(usbd_device *usbd_dev, struct usb_setup_data *req))
{
	(void)complete;
	(void)buf;
	(void)usbd_dev;

	switch(req->bRequest) {
	case USB_CDC_REQ_SET_CONTROL_LINE_STATE: {
		/*
		 * This Linux cdc_acm driver requires this to be implemented
		 * even though it's optional in the CDC spec, and we don't
		 * advertise it in the ACM functional descriptor.
		 */
		char local_buf[10];
		struct usb_cdc_notification *notif = (void *)local_buf;

		/* We echo signals back to host as notification. */
		notif->bmRequestType = 0xA1;
		notif->bNotification = USB_CDC_NOTIFY_SERIAL_STATE;
		notif->wValue = 0;
		notif->wIndex = 0;
		notif->wLength = 2;
		local_buf[8] = req->wValue & 3;
		local_buf[9] = 0;
		// usbd_ep_write_packet(0x83, buf, 10);
		return USBD_REQ_HANDLED;
		}
	case USB_CDC_REQ_SET_LINE_CODING: 
		if(*len < sizeof(struct usb_cdc_line_coding))
			return USBD_REQ_NOTSUPP;

		return USBD_REQ_HANDLED;
	}
	return USBD_REQ_NOTSUPP;
}


#define REG(x) (*(volatile uint32_t *)(x))
#define RCC_CR REG(0x40021000)
#define RCC_CFGR REG(0x40021004)
#define RCC_APB2ENR REG(0x40021018)
#define RCC_APB1ENR REG(0x4002101c)
#define FLASH_ACR REG(0x40022000)
#define GPIOA_CRH REG(0x40010804)
#define GPIOA_CLR REG(0x40010814)
#define DWT_CTRL REG(0xE0001000)
#define DWT_CYCCNT REG(0xE0001004)
#define DEMCR REG(0xE000EDFC)
#define GPIOB_CRL REG(0x40010c00)
#define GPIOB_CRH REG(0x40010c04)
#define GPIOB_SET REG(0x40010c10)
#define GPIOB_CLR REG(0x40010c14)
#define TIM1_CR1 REG(0x40012c00)
#define TIM1_EGR REG(0x40012c14)
#define TIM1_CCMR1 REG(0x40012c18)
#define TIM1_CCER REG(0x40012c20)
#define TIM1_PSC REG(0x40012c28)
#define TIM1_ARR REG(0x40012c2c)
#define TIM1_CCR1 REG(0x40012c34)
#define TIM1_BDTR REG(0x40012c44)
#define CS (1U<<9)
#define DATA (1U<<8)
#define CLK (1U<<7)
#define PSB (1U<<6)
#define RST (1U<<5)
static void delay(volatile uint32_t n){while(n--) __asm volatile("nop");}
static void lcd_byte(uint8_t b){for(int i=0;i<8;i++){GPIOB_CLR=CLK;if(b&128)GPIOB_SET=DATA;else GPIOB_CLR=DATA;delay(8);GPIOB_SET=CLK;delay(8);b<<=1;}GPIOB_CLR=CLK;}
static void lcd_send(uint8_t b,int data){GPIOB_SET=CS;delay(12);lcd_byte(data?0xfa:0xf8);lcd_byte(b&0xf0);lcd_byte(b<<4);uint32_t start=DWT_CYCCNT;while((uint32_t)(DWT_CYCCNT-start)<(72U*80U)){}GPIOB_CLR=CS;delay(12);}
static void lcd_init(void){GPIOB_CLR=CS|DATA|CLK|PSB|RST;GPIOB_CRL=(GPIOB_CRL&~0xfff00000U)|0x22200000U;GPIOB_CRH=(GPIOB_CRH&~0xffU)|0x22U;delay(2700000);GPIOB_SET=RST;delay(2700000);lcd_send(0x30,0);lcd_send(0x30,0);lcd_send(0x0c,0);lcd_send(1,0);delay(900000);}
static void pwm_init(void){GPIOA_CRH=(GPIOA_CRH&~15U)|10U;TIM1_PSC=71;TIM1_ARR=999;TIM1_CCR1=500;TIM1_CCMR1=(6U<<4)|(1U<<3);TIM1_CCER=1;TIM1_BDTR=1U<<15;TIM1_EGR=1;TIM1_CR1=(1U<<7)|1U;}
static int graphics_ready;
static void lcd_text(int row,const char *p){graphics_ready=0;lcd_send(0x34,0);static const uint8_t addr[]={0x80,0x90,0x88,0x98};lcd_send(0x30,0);lcd_send(addr[row],0);for(int i=0;i<16;i++){uint8_t c=' ';if(*p){c=(uint8_t)*p++;if(c<32||c>126)c='?';}lcd_send(c,1);}}
static void clock_init(void){RCC_CR|=1U<<16;while(!(RCC_CR&(1U<<17))){} FLASH_ACR=0x12;RCC_CFGR=(4U<<8)|(1U<<16)|(7U<<18);RCC_CR|=1U<<24;while(!(RCC_CR&(1U<<25))){} RCC_CFGR=(RCC_CFGR&~3U)|2U;while((RCC_CFGR&12U)!=8U){} RCC_APB2ENR|=(1U<<2)|(1U<<3)|(1U<<11);RCC_APB1ENR|=1U<<23;}
static char ring[512];static unsigned head,tail;static int overflow;
static void rx(usbd_device *u,uint8_t ep){(void)ep;char b[64];int n=usbd_ep_read_packet(u,1,b,64);for(int i=0;i<n;i++){unsigned next=(head+1)%sizeof(ring);if(next==tail)overflow=1;else{ring[head]=b[i];head=next;}}}
static void configured(usbd_device *u,uint16_t value){(void)value;usbd_ep_setup(u,1,USB_ENDPOINT_ATTR_BULK,64,rx);usbd_ep_setup(u,0x82,USB_ENDPOINT_ATTR_BULK,64,0);usbd_ep_setup(u,0x83,USB_ENDPOINT_ATTR_INTERRUPT,16,0);usbd_register_control_callback(u,USB_REQ_TYPE_CLASS|USB_REQ_TYPE_INTERFACE,USB_REQ_TYPE_TYPE|USB_REQ_TYPE_RECIPIENT,cdcacm_control_request);}
static int eq(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static void respond(usbd_device *u,const char *s){unsigned n=0;while(s[n])n++;for(int i=0;i<2000;i++){if(usbd_ep_write_packet(u,0x82,s,n)>0)return;usbd_poll(u);}}
static uint8_t frame[1024]; static unsigned frame_pos; static int frame_mode; static uint8_t frame_brightness; static uint32_t received_crc; static uint32_t last_rx_cycle;
static uint8_t previous_frame[1024];
static uint32_t last_draw_us;
static unsigned frame_index(unsigned row,unsigned word){return (row+(word>=8?32:0))*16+(word&7)*2;}
static void graphics_show(void){
 uint32_t began=DWT_CYCCNT;int full=!graphics_ready;
 if(full){lcd_send(0x30,0);lcd_send(1,0);delay(900000);lcd_send(0x34,0);lcd_send(0x36,0);graphics_ready=1;}
 for(unsigned row=0;row<32;row++){
  unsigned mask=0;
  for(unsigned w=0;w<16;w++){unsigned i=frame_index(row,w);if(full||frame[i]!=previous_frame[i]||frame[i+1]!=previous_frame[i+1])mask|=1U<<w;}
  unsigned w=0;
  while(w<16){
   while(w<16&&!(mask&(1U<<w)))w++;
   if(w==16)break;
   unsigned begin=w,end=w;
   for(unsigned next=w+1;next<16;next++){if(mask&(1U<<next)){if(next-end>2)break;end=next;}}
   lcd_send(0x80|row,0);lcd_send(0x80|begin,0);
   for(w=begin;w<=end;w++){unsigned i=frame_index(row,w);lcd_send(frame[i],1);lcd_send(frame[i+1],1);previous_frame[i]=frame[i];previous_frame[i+1]=frame[i+1];}
  }
 }
 last_draw_us=(uint32_t)(DWT_CYCCNT-began)/72U;
}
static uint32_t crc32_frame(void){uint32_t crc=0xffffffffU;for(unsigned i=0;i<1025;i++){crc^=i==0?frame_brightness:frame[i-1];for(int j=0;j<8;j++)crc=(crc>>1)^((0U-(crc&1U))&0xedb88320U);}return ~crc;}
static void command(usbd_device *u,char *s){
 if(eq(s,"PING")){respond(u,"OK PONG\r\n");return;}
 if(eq(s,"FRAME")){frame_mode=1;frame_pos=0;received_crc=0;last_rx_cycle=DWT_CYCCNT;return;}
 respond(u,"ERR COMMAND\r\n");
}
extern uint32_t _sidata,_sdata,_edata,_sbss,_ebss;
void Reset_Handler(void){uint32_t *src=&_sidata;for(uint32_t *p=&_sdata;p<&_edata;) *p++=*src++;for(uint32_t *p=&_sbss;p<&_ebss;) *p++=0;clock_init();DEMCR|=1U<<24;DWT_CYCCNT=0;DWT_CTRL|=1;GPIOA_CLR=1U<<12;GPIOA_CRH=(GPIOA_CRH&~(15U<<16))|(2U<<16);pwm_init();lcd_init();lcd_text(0,"USB LCD READY");lcd_text(1,"WAIT FOR PC");usbd_device *u=usbd_init(&st_usbfs_v1_usb_driver,&dev,&config,usb_strings,3,usbd_control_buffer,sizeof(usbd_control_buffer));usbd_register_set_config_callback(u,configured);GPIOA_CRH=(GPIOA_CRH&~(15U<<16))|(4U<<16);char line[128];unsigned pos=0;int bad=0;while(1){usbd_poll(u);if(frame_mode&&(uint32_t)(DWT_CYCCNT-last_rx_cycle)>144000000U){frame_mode=0;frame_pos=0;respond(u,"ERR TIMEOUT\r\n");}if(overflow){overflow=0;bad=1;}while(tail!=head){uint8_t c=(uint8_t)ring[tail];tail=(tail+1)%sizeof(ring);if(frame_mode){
 last_rx_cycle=DWT_CYCCNT;
 if(frame_pos==0)frame_brightness=c;
 else if(frame_pos<=1024)frame[frame_pos-1]=c;
 else received_crc|=((uint32_t)c)<<((frame_pos-1025)*8);
 frame_pos++;
 if(frame_pos==1029){frame_mode=0;if(crc32_frame()!=received_crc){respond(u,"ERR CRC32\r\n");}else if(frame_brightness>100){respond(u,"ERR BRIGHT\r\n");}else{TIM1_CCR1=(unsigned)frame_brightness*10;graphics_show();respond(u,"OK FRAME\r\n");}}
 continue;}
if(c=='\r')continue;if(c=='\n'){if(bad){respond(u,"ERR TOO LONG\r\n");}else{line[pos]=0;command(u,line);}pos=0;bad=0;}else if(pos<sizeof(line)-1)line[pos++]=c;else bad=1;}}}
__attribute__((section(".vectors"),used)) const uintptr_t vectors[]={0x20005000,(uintptr_t)Reset_Handler};
