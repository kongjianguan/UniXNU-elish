#import <Foundation/Foundation.h>
#import <xpc/xpc.h>
#import <mach/mach.h>

#define EP_SERVICE "local.elish.performanced"

#ifdef __cplusplus
extern "C"
#endif
void xpc_dictionary_get_audit_token(xpc_object_t, audit_token_t *);

static inline NSDictionary *EPDecode(xpc_object_t message, size_t limit) {
    if (!message || xpc_get_type(message) != XPC_TYPE_DICTIONARY) return nil;
    size_t length = 0;
    const void *bytes = xpc_dictionary_get_data(message,"payload",&length);
    if (!bytes || !length || length > limit) return nil;
    id value = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:bytes length:length]
                                              options:0 error:NULL];
    return [value isKindOfClass:NSDictionary.class] ? value : nil;
}

static inline NSDictionary *EPExchange(NSDictionary *body) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:body options:0 error:NULL];
    if (!data.length || data.length > 2048) return nil;
    dispatch_queue_t queue = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
    xpc_connection_t connection = xpc_connection_create_mach_service(EP_SERVICE,queue,
                                                                     XPC_CONNECTION_MACH_SERVICE_PRIVILEGED);
    if (!connection) return nil;
    xpc_connection_set_event_handler(connection,^(xpc_object_t event) { (void)event; });
    xpc_connection_resume(connection);
    xpc_object_t packet = xpc_dictionary_create(NULL,NULL,0);
    xpc_dictionary_set_data(packet,"payload",data.bytes,data.length);
    __block NSDictionary *result = nil;
    dispatch_semaphore_t completed = dispatch_semaphore_create(0);
    xpc_connection_send_message_with_reply(connection,packet,queue,^(xpc_object_t reply) {
        @autoreleasepool {
            if (xpc_get_type(reply) == XPC_TYPE_DICTIONARY) {
                audit_token_t sender = {};
                xpc_dictionary_get_audit_token(reply,&sender);
                if (sender.val[1] == 0 && sender.val[5] > 1) result = EPDecode(reply,512*1024);
            }
            dispatch_semaphore_signal(completed);
        }
    });
    long timeout = dispatch_semaphore_wait(completed,dispatch_time(DISPATCH_TIME_NOW,4*NSEC_PER_SEC));
    xpc_connection_cancel(connection);
    return timeout ? nil : result;
}
