/* The bit of boost::thread_group rombuild uses. The package only has Boost.Thread as a GCC 3.4 import library.
   The workers drain a shared queue (r_rom.cpp), so running each in create_thread() gives the same image, in a
   fixed order; the first one does all the work. */
#ifndef WIN_SHIM_BOOST_THREAD
#define WIN_SHIM_BOOST_THREAD
#include <boost/thread/mutex.hpp>
namespace boost {
class thread_group {
public:
	template <class F> void create_thread(F f) { f(); }
	void join_all() {}
};
}
#endif
