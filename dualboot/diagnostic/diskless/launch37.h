// SPDX-License-Identifier: MIT
// Only the selected, twice-confirmed diskless diagnostic may use this path.
// All reservations belong to this call. The B source is read-only throughout.
#include <Protocol/GraphicsOutput.h>
#include <Protocol/LoadedImage.h>
#include "sample37.inc"
#include "efi_view36.h"
#include "jump37.inc"

extern int prepare37(const VOID *,VOID *,const UINT8 *,UINT8 *);
extern const UINT8 init37[];
#define BASE37 0xb2000000ULL
#define TREE37 0xba000000ULL
#define SPAN37 0x22d0000ULL
#define REPORT_ERR(n) EFIERR(0x3700U+(n))

static int route37(EFI_BOOT_SERVICES *bs, EFI_HANDLE self)
{
    EFI_LOADED_IMAGE_PROTOCOL *image=NULL;
    EFI_GUID guid=EFI_LOADED_IMAGE_PROTOCOL_GUID;
    static const CHAR16 option[]=L"muyu.diskless37";
    if (bs->HandleProtocol(self,&guid,(VOID **)&image)!=EFI_SUCCESS || !image) return -1;
    if (!image->LoadOptionsSize && !image->LoadOptions) return 0;
    if (!image->LoadOptions || image->LoadOptionsSize!=sizeof(option)) return -1;
    for (UINTN i=0;i<sizeof(option)/sizeof(option[0]);i++)
        if (((const CHAR16 *)image->LoadOptions)[i]!=option[i]) return -1;
    return 1;
}

static BOOLEAN view37(EFI_BOOT_SERVICES *bs)
{
    EFI_GUID guid=EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
    EFI_GRAPHICS_OUTPUT_PROTOCOL *g=NULL;
    UINT64 attr=0, summary=efi_view35(bs,&attr);
#ifdef LAB37
    if (summary!=0x12b000127ULL || attr!=8) return FALSE;
#else
    if (summary!=0x12b00013fULL || attr!=0x100f) return FALSE;
#endif
    if (bs->LocateProtocol(&guid,NULL,(VOID **)&g)!=EFI_SUCCESS || !g || !g->Mode ||
        !g->Mode->Info || g->Mode->SizeOfInfo<sizeof(EFI_GRAPHICS_OUTPUT_MODE_INFORMATION))
        return FALSE;
    EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *i=g->Mode->Info;
    return g->Mode->FrameBufferBase==0xe3940000ULL && g->Mode->FrameBufferSize==3200*2136*4 &&
           i->HorizontalResolution==3200 && i->VerticalResolution==2136 &&
           i->PixelsPerScanLine==3200 && i->PixelFormat==PixelBlueGreenRedReserved8BitPerColor;
}

static BOOLEAN source37(EFI_BOOT_SERVICES *bs)
{
    const UINT8 *p=(const UINT8 *)VM31_ORIG_RD;
    return reserved31(bs) && crc31(bs,(VOID *)VM31_ORIG_DT,VM31_DT,(UINT32)report[14]) &&
        crc31(bs,p,VM31_RD,(UINT32)(report[14]>>32)) && crc31(bs,p,20026575,0x458cb6d8U) &&
        crc31(bs,p+20026575,2307770,0xf686d27fU) && crc31(bs,p+22336719,205,0x5d186de7U);
}

static VOID cache37(UINT64 at,UINTN bytes)
{
    UINT64 ctr;
    __asm__ volatile("mrs %0, ctr_el0":"=r"(ctr));
    UINT64 step=4ULL<<((ctr>>16)&15);
    for (UINT64 p=at;p<at+bytes;p+=step)
        __asm__ volatile("dc civac, %0"::"r"(p):"memory");
    __asm__ volatile("dsb sy\nisb":::"memory");
}

static EFI_STATUS exit37(EFI_BOOT_SERVICES *bs,EFI_HANDLE self)
{
    UINTN n=sizeof(map31),key,step;
    UINT32 version;
    if (bs->GetMemoryMap(&n,(VOID *)map31,&key,&step,&version)!=EFI_SUCCESS)
        return REPORT_ERR(0x40);
    EFI_STATUS rc=bs->ExitBootServices(self,key);
    if (rc==EFI_INVALID_PARAMETER) {
        n=sizeof(map31);
        rc=bs->GetMemoryMap(&n,(VOID *)map31,&key,&step,&version);
        if (rc==EFI_SUCCESS) rc=bs->ExitBootServices(self,key);
    }
    // No firmware calls after exit. After a partially failed exit we cannot
    // safely return to graphics either. Manual reset still boots production B.
    if (rc!=EFI_SUCCESS) for (;;) __asm__ volatile("wfe");
    enter37(BASE37,BASE37+SPAN37,VM31_END,VM31_END+EFI_SIZE_TO_PAGES(VM31_RD)*4096,
            TREE37,TREE37+0x200000);
}

static EFI_STATUS diskless37(EFI_HANDLE self, EFI_BOOT_SERVICES *bs, EFI_DECOMPRESS_PROTOCOL *decoder)
{
    const UINT64 loc[]={BASE37,VM31_END,TREE37};
    const UINTN pages[]={SPAN37>>12,EFI_SIZE_TO_PAGES(VM31_RD),512};
    UINT64 el,ctr;
    __asm__ volatile("mrs %0, CurrentEL":"=r"(el));
    __asm__ volatile("mrs %0, ctr_el0":"=r"(ctr));
    if ((el!=4 && el!=8) || ((ctr>>16)&15)>10) return REPORT_ERR(1);
    _Static_assert(BASE37+SPAN37<=VM31_BASE && VM31_ORIG_DT+VM31_DT<=VM31_ORIG_RD &&
                   VM31_ORIG_RD+VM31_RD<=VM31_END && VM31_END+EFI_SIZE_TO_PAGES(VM31_RD)*4096<=TREE37 &&
                   VM31_RAW<SPAN37 && VM31_DT<0x200000, "layout");
    if (report[1]!=VM31_ORIG_DT || report[2]!=VM31_DT || report[3]!=VM31_ORIG_RD ||
        report[4]!=VM31_RD || report[5]!=0x150342422d2d5959ULL || report[6] ||
        report[12]!=0x3fd8000 || report[15]!=0x4d3231) return REPORT_ERR(2);
    if (!source37(bs)) return REPORT_ERR(3);
    if (!view37(bs)) return REPORT_ERR(4);
    UINT32 size,temp;
    if ((UINTN)end31-(UINTN)sample31!=VM31_BUF || !crc31(bs,sample31,VM31_BUF,0x87e176f0U) ||
        !crc31(bs,init37,460519U,0x60dfcb75U) ||
        decoder->GetInfo(decoder,(VOID *)sample31,VM31_BUF,&size,&temp)!=EFI_SUCCESS ||
        size!=VM31_RAW || !temp || temp>1024*1024) return REPORT_ERR(5);
    UINTN claimed=0;
    EFI_STATUS status;
    for (;claimed<3;claimed++) {
        EFI_PHYSICAL_ADDRESS at=loc[claimed];
        status=REPORT_ERR(0x10+claimed);
        if (bs->AllocatePages(AllocateAddress,EfiLoaderData,pages[claimed],&at)!=EFI_SUCCESS) goto done;
        if (at!=loc[claimed]) {
            if (bs->FreePages(at,pages[claimed])!=EFI_SUCCESS) status=REPORT_ERR(0x51);
            goto done;
        }
        cache37(at,pages[claimed]*4096);
        bs->SetMem((VOID *)at,pages[claimed]*4096,0);
    }
    status=REPORT_ERR(0x14);
    VOID *tmp=NULL;
    if (bs->AllocatePool(EfiLoaderData,temp,&tmp)!=EFI_SUCCESS) goto done;
    EFI_STATUS unpack=decoder->Decompress(decoder,(VOID *)sample31,VM31_BUF,(VOID *)BASE37,size,tmp,temp);
    bs->SetMem(tmp,temp,0);
    if (bs->FreePool(tmp)!=EFI_SUCCESS || unpack!=EFI_SUCCESS) goto done;
    status=REPORT_ERR(0x15);
    const UINT64 *image=(const UINT64 *)BASE37;
    if (image[1] || image[2]!=SPAN37 || image[3]!=10 || (UINT32)image[7]!=0x644d5241 ||
        !crc31(bs,image,size,0xd0e4493aU) || !zero31((VOID *)(BASE37+size),SPAN37-size)) goto done;
    bs->CopyMem((VOID *)VM31_END,(VOID *)VM31_ORIG_RD,VM31_RD);
    if (!source37(bs) || !crc31(bs,(VOID *)VM31_END,VM31_RD,(UINT32)(report[14]>>32))) goto done;
    int code=prepare37((VOID *)VM31_ORIG_DT,(VOID *)TREE37,(VOID *)VM31_ORIG_RD,(VOID *)VM31_END);
    if (code) { status=REPORT_ERR(0x20+code); goto done; }
    status=REPORT_ERR(0x30);
    UINT32 tree_crc,rd_crc;
    if (bs->CalculateCrc32((VOID *)TREE37,0x200000,&tree_crc)!=EFI_SUCCESS ||
        bs->CalculateCrc32((VOID *)VM31_END,VM31_RD,&rd_crc)!=EFI_SUCCESS) goto done;
    for (UINTN i=0;i<3;i++) cache37(loc[i],pages[i]*4096);
    if (!source37(bs) || !view37(bs) || !crc31(bs,image,size,0xd0e4493aU) ||
        !crc31(bs,(VOID *)TREE37,0x200000,tree_crc) ||
        !crc31(bs,(VOID *)VM31_END,VM31_RD,rd_crc) ||
        !crc31(bs,(VOID *)VM31_END,460519U,0x60dfcb75U)) goto done;
    status=exit37(bs,self);
done:
    while (claimed) {
        UINTN i=--claimed;
        bs->SetMem((VOID *)loc[i],pages[i]*4096,0);
        cache37(loc[i],pages[i]*4096);
        if (!zero31((VOID *)loc[i],pages[i]*4096)) status=REPORT_ERR(0x52);
        if (bs->FreePages(loc[i],pages[i])!=EFI_SUCCESS) status=REPORT_ERR(0x53);
    }
    return status;
}
