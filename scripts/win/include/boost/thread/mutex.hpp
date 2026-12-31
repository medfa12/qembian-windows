/* The bit of boost::mutex rombuild uses; the shim's thread_group runs its workers one after the other. */
#ifndef WIN_SHIM_BOOST_MUTEX
#define WIN_SHIM_BOOST_MUTEX
namespace boost {
class mutex {
public:
	void lock() {}
	void unlock() {}
	struct scoped_lock { explicit scoped_lock(mutex&) {} };
};
}
#endif
