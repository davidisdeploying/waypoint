import {fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {beforeEach,expect,it,vi} from 'vitest';
import {NetworkVideoSlides} from './NetworkVideoSlides';
import {studyGet} from '../api';
vi.mock('../api',()=>({studyGet:vi.fn()}));
beforeEach(()=>vi.clearAllMocks());
function open(){return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><NetworkVideoSlides videoId="AYgXr1dynKU" title="OSI model"/></QueryClientProvider>);}
it('opens saved source captures without starting study and filters short states separately',async()=>{
 vi.mocked(studyGet).mockResolvedValue({stableCount:1,scope:'Automated detection is not exhaustive.',frames:[{id:'one',imageUrl:'/private/one.jpg',timestampSeconds:12.5,width:1920,height:1080,caption:'OSI model · 0:12',youtubeUrl:'https://www.youtube.com/watch?v=AYgXr1dynKU&t=12',creator:'Professor Messer',reviewStatus:'stable_auto_detected',ocrText:'routers and networks'},{id:'two',imageUrl:'/private/two.jpg',timestampSeconds:20,width:1920,height:1080,caption:'OSI model · 0:20',youtubeUrl:'https://www.youtube.com/watch?v=AYgXr1dynKU&t=20',creator:'Professor Messer',reviewStatus:'transition_or_short_state_candidate',ocrText:'TLS encryption'}]});
 open();expect(studyGet).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Show slide captures for OSI model'}));await screen.findByText('Return to the visual explanation.');expect(studyGet).toHaveBeenCalledWith('network-course/videos/AYgXr1dynKU/frames');expect(screen.getAllByRole('img')).toHaveLength(1);expect(screen.getByRole('link',{name:'Watch from 0:12 ↗'})).toHaveAttribute('href','https://www.youtube.com/watch?v=AYgXr1dynKU&t=12');
 fireEvent.click(screen.getByRole('checkbox'));expect(screen.getAllByRole('img')).toHaveLength(2);fireEvent.change(screen.getByRole('searchbox'),{target:{value:'TLS'}});expect(screen.getAllByRole('img')).toHaveLength(1);expect(screen.getByRole('img')).toHaveAttribute('src','/private/two.jpg');
});
it('shows a clear empty source state without recording progress',async()=>{
 vi.mocked(studyGet).mockResolvedValue({frames:[],stableCount:0,scope:'No source captures'});open();fireEvent.click(screen.getByRole('button',{name:'Show slide captures for OSI model'}));await screen.findByText('No video captures are available for this lesson yet.');await waitFor(()=>expect(studyGet).toHaveBeenCalledTimes(1));
});
